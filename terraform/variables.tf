variable "project_id" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "bucket_name" { type = string }
variable "google_client_id" { type = string }
variable "backend_image" { type = string }
variable "frontend_image" { type = string }
variable "billing_account" { type = string }
variable "github_repository" { type = string }
variable "github_deploy_ref" {
  type    = string
  default = "refs/heads/main"
}
variable "notification_channels" {
  type    = list(string)
  default = []
}
variable "budget_amount" {
  type    = number
  default = 20
}
variable "environment" {
  type    = string
  default = "dev"
}