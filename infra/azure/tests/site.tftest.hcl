mock_provider "azapi" {}

run "static_host_configuration" {
  command = plan

  variables {
    site_storage_account = "datalyzmwebexample"
  }

  assert {
    condition = (
      azapi_resource.site.body.sku.name == "Standard_LRS" &&
      !azapi_resource.site.body.properties.allowSharedKeyAccess &&
      !azapi_resource.site.body.properties.allowBlobPublicAccess &&
      azapi_resource.site.body.properties.supportsHttpsTrafficOnly
    )
    error_message = "The app must use LRS storage, Entra-only blob writes and HTTPS."
  }

  assert {
    condition     = azapi_update_resource.static_website.body.properties.staticWebsite.indexDocument == "index.html"
    error_message = "Azure must serve the Vite entry page."
  }
}
