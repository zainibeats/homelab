locals {
  vm_ip = split("/", var.ipv4_cidr)[0]
}

output "vm_id" {
  value       = proxmox_virtual_environment_vm.main.vm_id
  description = "Proxmox VM ID of the AI box."
}

output "vm_ip" {
  value       = local.vm_ip
  description = "Static IPv4 address of the AI box."
}

output "ssh_command" {
  value       = "ssh -i ${var.private_key_path} ${var.admin_username}@${local.vm_ip}"
  description = "SSH command to connect to the AI box."
}

output "studio_api_url" {
  value       = "http://${local.vm_ip}:8888/v1"
  description = "Unsloth Studio OpenAI-compatible API URL (default port 8888) when Studio listens on the LAN."
}
