variable "aws_account_id" {
  type    = string
  default = "040832393314"
}

variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "environment" {
  type    = string
  default = "demo"
  validation {
    condition     = contains(["dev", "demo", "prod"], var.environment)
    error_message = "Choose dev, demo, or prod."
  }
}

variable "website_origin" {
  type = string
  validation {
    condition     = can(regex("^https://[a-z0-9]+([.]z[0-9]+)?[.]web[.]core[.]windows[.]net$", var.website_origin))
    error_message = "Provide the Azure static website HTTPS origin without a trailing slash."
  }
}

variable "enable_localhost" {
  type    = bool
  default = false
}

variable "reserve_concurrency" {
  type        = bool
  default     = false
  description = "Reserve 5 API and 2 analyzer slots when the account quota allows it."
}

variable "entra_tenant_id" {
  type    = string
  default = "5028863c-4ab2-4b1e-a0a0-f97fc4963c82"
}

variable "entra_api_client_id" {
  type    = string
  default = "7794f600-f0e8-4025-93af-25f8f3325dff"
}

variable "entra_web_client_id" {
  type    = string
  default = "c165a626-1212-4150-afa2-d990f4dd2fcf"
}
