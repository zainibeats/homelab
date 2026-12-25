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

  validation {
    condition     = alltrue([for node in values(var.nodes) : contains(["server", "agent"], node.role)])
    error_message = "Each node's role must be \"server\" or \"agent\"."
  }

  validation {
    condition     = length([for node in values(var.nodes) : node if node.role == "server"]) % 2 == 1
    error_message = "Use an odd number of server nodes (1, 3, 5)."
  }

  validation {
    condition     = alltrue([for node in values(var.nodes) : can(cidrnetmask(node.ipv4_cidr))])
    error_message = "ipv4_cidr must be in CIDR notation, e.g. 192.0.2.211/24."
  }

  validation {
    condition     = length(distinct([for node in values(var.nodes) : node.vm_id])) == length(var.nodes)
    error_message = "Each node must have a unique vm_id."
  }

  validation {
    condition     = length(distinct([for node in values(var.nodes) : split("/", node.ipv4_cidr)[0]])) == length(var.nodes)
    error_message = "Each node must have a unique ipv4 address."
  }

  validation {
    condition     = alltrue([for node in keys(var.nodes) : can(regex("^[a-z][a-z0-9-]*$", node))])
    error_message = "Node names must start with a lowercase letter and contain only lowercase letters, numbers, and hyphens."
  }
}
