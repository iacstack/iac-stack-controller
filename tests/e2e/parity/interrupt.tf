# Only the dedicated fault workflow adds this local barrier to its working copy.
resource "terraform_data" "barrier" {
  count      = var.message == "interrupt-middle" ? 1 : 0
  depends_on = [kubernetes_config_map_v1.example]
  provisioner "local-exec" {
    command = "touch /tmp/apply-barrier && sleep 90"
  }
}
