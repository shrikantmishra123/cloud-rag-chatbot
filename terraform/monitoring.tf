resource "google_logging_metric" "ingestion_failures" {
  name   = "rag_ingestion_failures_${var.environment}"
  filter = "resource.type=\"cloud_run_revision\" AND jsonPayload.event=\"ingestion_failed\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
  depends_on = [google_project_service.api]
}
resource "google_monitoring_alert_policy" "ingestion_failures" {
  display_name          = "RAG ${var.environment}: ingestion failures"
  combiner              = "OR"
  notification_channels = var.notification_channels
  conditions {
    display_name = "Ingestion failures detected"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.ingestion_failures.name}\" AND resource.type=\"cloud_run_revision\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
  alert_strategy { auto_close = "1800s" }
}
resource "google_logging_metric" "database_failures" {
  name   = "rag_database_failures_${var.environment}"
  filter = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.backend.name}\" AND jsonPayload.event=\"database_connection_failed\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
  depends_on = [google_project_service.api]
}
resource "google_monitoring_alert_policy" "database_failures" {
  display_name          = "RAG ${var.environment}: database connection failures"
  combiner              = "OR"
  notification_channels = var.notification_channels
  conditions {
    display_name = "Database connection failures detected"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.database_failures.name}\" AND resource.type=\"cloud_run_revision\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
  alert_strategy { auto_close = "1800s" }
}
locals {
  run_alerts = {
    errors = {
      display_name = "Server error volume"
      filter       = "metric.type=\"run.googleapis.com/request_count\" AND resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.backend.name}\" AND metric.labels.response_code_class=\"5xx\""
      aligner      = "ALIGN_RATE"
      threshold    = 0.05
    }
    requests = {
      display_name = "High request volume"
      filter       = "metric.type=\"run.googleapis.com/request_count\" AND resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.backend.name}\""
      aligner      = "ALIGN_RATE"
      threshold    = 1.0
    }
    latency = {
      display_name = "High p95 response latency"
      filter       = "metric.type=\"run.googleapis.com/request_latencies\" AND resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${google_cloud_run_v2_service.backend.name}\""
      aligner      = "ALIGN_PERCENTILE_95"
      threshold    = 10000.0
    }
  }
}
resource "google_monitoring_alert_policy" "run" {
  for_each              = local.run_alerts
  display_name          = "RAG ${var.environment}: ${each.value.display_name}"
  combiner              = "OR"
  notification_channels = var.notification_channels
  conditions {
    display_name = each.value.display_name
    condition_threshold {
      filter          = each.value.filter
      comparison      = "COMPARISON_GT"
      threshold_value = each.value.threshold
      duration        = "300s"
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = each.value.aligner
      }
    }
  }
  alert_strategy { auto_close = "1800s" }
}
resource "google_monitoring_dashboard" "overview" {
  dashboard_json = jsonencode({
    displayName = "RAG ${var.environment} overview"
    gridLayout = { columns = "2", widgets = [
      { title = "Cloud Run requests", xyChart = { dataSets = [{ timeSeriesQuery = { timeSeriesFilter = { filter = "metric.type=\"run.googleapis.com/request_count\" resource.type=\"cloud_run_revision\"", aggregation = { alignmentPeriod = "60s", perSeriesAligner = "ALIGN_RATE" } } }, plotType = "LINE" }] } },
      { title = "Cloud SQL CPU utilization", xyChart = { dataSets = [{ timeSeriesQuery = { timeSeriesFilter = { filter = "metric.type=\"cloudsql.googleapis.com/database/cpu/utilization\" resource.type=\"cloudsql_database\"", aggregation = { alignmentPeriod = "60s", perSeriesAligner = "ALIGN_MEAN" } } }, plotType = "LINE" }] } }
    ] }
  })
  depends_on = [google_project_service.api]
}