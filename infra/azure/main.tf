terraform {
  required_version = "~> 1.14"
  required_providers {
    azapi = {
      source  = "Azure/azapi"
      version = "~> 2.9"
    }
  }
  backend "azurerm" {
    use_azuread_auth = true
  }
}

provider "azapi" {
  subscription_id        = var.subscription_id
  disable_default_output = true
}

variable "subscription_id" {
  type    = string
  default = "68a24d37-0e0c-4f9c-883d-7d512a69fbd1"
}

variable "resource_group_name" {
  type    = string
  default = "datalyzm-demo-web-rg"
}

variable "site_storage_account" {
  type = string
  validation {
    condition     = can(regex("^datalyzmweb[a-z0-9]{3,13}$", var.site_storage_account))
    error_message = "Use a globally unique lowercase storage name beginning with datalyzmweb."
  }
}

variable "location" {
  type    = string
  default = "northeurope"
}

resource "azapi_resource" "site" {
  type      = "Microsoft.Storage/storageAccounts@2025-06-01"
  name      = var.site_storage_account
  parent_id = "/subscriptions/${var.subscription_id}/resourceGroups/${var.resource_group_name}"
  location  = var.location
  tags      = { Project = "Datalyzm", Environment = "demo", ManagedBy = "Terraform" }

  body = {
    kind = "StorageV2"
    sku  = { name = "Standard_LRS" }
    properties = {
      accessTier                   = "Hot"
      allowBlobPublicAccess        = false
      allowSharedKeyAccess         = false
      defaultToOAuthAuthentication = true
      minimumTlsVersion            = "TLS1_2"
      supportsHttpsTrafficOnly     = true
      publicNetworkAccess          = "Enabled"
    }
  }
}

resource "azapi_update_resource" "static_website" {
  type        = "Microsoft.Storage/storageAccounts/blobServices@2026-04-01"
  resource_id = "${azapi_resource.site.id}/blobServices/default"
  body = {
    properties = {
      staticWebsite = { enabled = true, indexDocument = "index.html" }
    }
  }
}

data "azapi_resource" "site" {
  type                   = azapi_resource.site.type
  resource_id            = azapi_resource.site.id
  response_export_values = ["properties.primaryEndpoints.web"]
  depends_on             = [azapi_update_resource.static_website]
}

output "site_url" {
  value = data.azapi_resource.site.output.properties.primaryEndpoints.web
}

output "site_account" {
  value = azapi_resource.site.name
}
