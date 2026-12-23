variable "proxmox_endpoint" {
  type = string
}

variable "proxmox_api_token" {
  type      = string
  sensitive = true
}

variable "proxmox_insecure" {
  type    = bool
  default = true
}

variable "node_name" {
  type = string
}

variable "template_vm_id" {
  type = number
}

variable "disk_interface" {
  type    = string
  default = "scsi0"
}

variable "vm_datastore_id" {
  type    = string
  default = "local-lvm"
}

variable "network_bridge" {
  type    = string
  default = "vmbr0"
}

variable "vlan_id" {
  type    = number
  default = null
}

variable "ipv4_gateway" {
  type = string
}

variable "dns_servers" {
  type = list(string)
}

variable "admin_username" {
  type    = string
  default = "debian"
}

variable "public_key_path" {
  type    = string
  default = "~/.ssh/id_ed25519.pub"
}

variable "qemu_agent_enabled" {
  type    = bool
  default = false
}

variable "start_on_boot" {
  type    = bool
  default = false
}

variable "nodes" {
  type = map(object({
    vm_id     = number
    role      = string
    ipv4_cidr = string
    cores     = number
    memory_mb = number
    disk_gb   = number
  }))
}
