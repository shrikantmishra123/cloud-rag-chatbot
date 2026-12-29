locals {
  apis = toset(["run.googleapis.com", "artifactregistry.googleapis.com", "sqladmin.googleapis.com", "servicenetworking.googleapis.com", "compute.googleapis.com", "aiplatform.googleapis.com", "secretmanager.googleapis.com", "monitoring.googleapis.com", "logging.googleapis.com", "cloudbilling.googleapis.com", "billingbudgets.googleapis.com", "iam.googleapis.com", "iamcredentials.googleapis.com"])
}
data "google_project" "current" {
  project_id = var.project_id
}
resource "google_project_service" "api" {
  for_each           = local.apis
  service            = each.value
  disable_on_destroy = false
}
resource "google_service_account" "runtime" {
  account_id   = "rag-runtime-${var.environment}"
  display_name = "RAG backend runtime"
}
resource "google_service_account" "ingestion" {
  account_id   = "rag-ingestion-${var.environment}"
  display_name = "Reserved for future asynchronous ingestion"
}
resource "google_service_account" "frontend" {
  account_id   = "rag-frontend-${var.environment}"
  display_name = "RAG frontend"
}
resource "google_service_account" "deployer" {
  account_id   = "rag-deployer-${var.environment}"
  display_name = "RAG CI deployer"
}
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "rag-github-${var.environment}"
  depends_on                = [google_project_service.api]
}
resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }
  attribute_condition = "assertion.repository == '${var.github_repository}' && assertion.ref == '${var.github_deploy_ref}' && assertion.environment == '${var.environment}'"
  oidc { issuer_uri = "https://token.actions.githubusercontent.com" }
}
resource "google_service_account_iam_member" "github" {
  service_account_id = google_service_account.deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repository}"
}
resource "google_project_iam_member" "deployer" {
  for_each = toset(["roles/run.developer", "roles/artifactregistry.writer"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.deployer.email}"
}
resource "google_service_account_iam_member" "deployer_act_as" {
  for_each = {
    runtime  = google_service_account.runtime.name
    frontend = google_service_account.frontend.name
  }
  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.deployer.email}"
}
resource "google_storage_bucket" "documents" {
  name                        = var.bucket_name
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
}
resource "google_storage_bucket_iam_member" "runtime" {
  bucket = google_storage_bucket.documents.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.runtime.email}"
}
resource "google_project_iam_member" "runtime_ai" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.runtime.email}"
}
resource "google_artifact_registry_repository" "images" {
  location      = var.region
  repository_id = "rag-${var.environment}"
  format        = "DOCKER"
  depends_on    = [google_project_service.api]
}
resource "google_compute_network" "private" {
  name                    = "rag-${var.environment}"
  auto_create_subnetworks = false
  depends_on              = [google_project_service.api]
}
resource "google_compute_subnetwork" "run" {
  name          = "rag-run-${var.environment}"
  ip_cidr_range = "10.20.0.0/24"
  region        = var.region
  network       = google_compute_network.private.id
}
resource "google_compute_global_address" "private_services" {
  name          = "rag-sql-${var.environment}"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 16
  network       = google_compute_network.private.id
}
resource "google_service_networking_connection" "private_services" {
  network                 = google_compute_network.private.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_services.name]
  depends_on              = [google_project_service.api]
}
resource "google_sql_database_instance" "postgres" {
  name                = "rag-postgres-${var.environment}"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = true
  settings {
    tier              = "db-custom-1-3840"
    availability_type = "ZONAL"
    disk_size         = 10
    backup_configuration { enabled = true }
    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.private.id
      ssl_mode        = "ENCRYPTED_ONLY"
    }
  }
  depends_on = [google_service_networking_connection.private_services]
}
resource "google_sql_database" "database" {
  name     = "rag"
  instance = google_sql_database_instance.postgres.name
}
resource "google_secret_manager_secret" "database_url" {
  secret_id = "rag-database-url-${var.environment}"
  replication {
    auto {}
  }
  depends_on = [google_project_service.api]
}
resource "google_secret_manager_secret_iam_member" "runtime" {
  secret_id = google_secret_manager_secret.database_url.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}
resource "google_secret_manager_secret" "frontend_auth" {
  secret_id = "rag-frontend-auth-${var.environment}"
  replication {
    auto {}
  }
  depends_on = [google_project_service.api]
}
resource "google_secret_manager_secret_iam_member" "frontend_auth" {
  secret_id = google_secret_manager_secret.frontend_auth.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.frontend.email}"
}
resource "google_cloud_run_v2_service" "backend" {
  name     = "rag-backend-${var.environment}"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"
  template {
    service_account                  = google_service_account.runtime.email
    max_instance_request_concurrency = 10
    timeout                          = "300s"
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    vpc_access {
      network_interfaces {
        network    = google_compute_network.private.id
        subnetwork = google_compute_subnetwork.run.id
      }
      egress = "PRIVATE_RANGES_ONLY"
    }
    containers {
      image = var.backend_image
      resources { limits = { cpu = "1", memory = "1Gi" } }
      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "GOOGLE_CLOUD_LOCATION"
        value = var.region
      }
      env {
        name  = "BUCKET_NAME"
        value = google_storage_bucket.documents.name
      }
      env {
        name  = "GOOGLE_CLIENT_ID"
        value = var.google_client_id
      }
      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.database_url.secret_id
            version = "latest"
          }
        }
      }
      startup_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        initial_delay_seconds = 0
        period_seconds        = 10
        failure_threshold     = 12
      }
      liveness_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        period_seconds    = 30
        failure_threshold = 3
      }
    }
  }
  depends_on = [google_project_service.api, google_secret_manager_secret_iam_member.runtime]
}
resource "google_cloud_run_v2_service" "frontend" {
  name     = "rag-frontend-${var.environment}"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"
  template {
    service_account  = google_service_account.frontend.email
    timeout          = "300s"
    session_affinity = true
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image = var.frontend_image
      resources { limits = { cpu = "1", memory = "1Gi" } }
      env {
        name  = "BACKEND_URL"
        value = google_cloud_run_v2_service.backend.uri
      }
      volume_mounts {
        name       = "frontend-auth"
        mount_path = "/home/appuser/.streamlit"
      }
    }
    volumes {
      name = "frontend-auth"
      secret {
        secret = google_secret_manager_secret.frontend_auth.secret_id
        items {
          version = "latest"
          path    = "secrets.toml"
        }
      }
    }
  }
  depends_on = [google_secret_manager_secret_iam_member.frontend_auth]
}
resource "google_cloud_run_v2_service_iam_member" "public_backend" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.backend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
resource "google_cloud_run_v2_service_iam_member" "public_frontend" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.frontend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
resource "google_billing_budget" "monthly" {
  billing_account = var.billing_account
  display_name    = "RAG ${var.environment} monthly budget"
  budget_filter { projects = ["projects/${data.google_project.current.number}"] }
  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.budget_amount)
    }
  }
  threshold_rules { threshold_percent = 0.5 }
  threshold_rules { threshold_percent = 0.8 }
  threshold_rules { threshold_percent = 1.0 }
}