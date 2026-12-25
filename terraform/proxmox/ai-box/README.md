# Proxmox AI Box

Terraform for a Debian 13 VM on Proxmox VE with an NVIDIA GPU passed through, used to run local LLMs with Unsloth Studio (llama.cpp) for the [local worker](../../../automation/local-worker/README.md) and Hermes Agent. Instead of cloning a template, it builds the VM from the Debian cloud image with q35 + OVMF, which PCIe passthrough needs. Models live on a separate disk, so the OS can be rebuilt without downloading them again.

**Runs on:** a Proxmox node with an NVIDIA GPU ready for passthrough

## Prerequisites

- **GPU passthrough ready on the node:** IOMMU enabled, GPU bound to `vfio-pci`, host drivers blocklisted.
- **PCI resource mapping** for the GPU with all functions (GPU + HDMI audio) included (Datacenter → Resource Mappings). Its name goes in `gpu_mapping`.
- **Proxmox VE 8.4+** and the `import` content type on the image datastore. Add `import` to the datastore's existing content list. Check the current list with `pvesm status --content import` or `/etc/pve/storage.cfg` first, because `--content` replaces the whole list:

  ```bash
  pvesm set local --content <existing>,import
  ```

- **API token** with these privileges (whatever role it has):
  - `Mapping.Use` on the GPU mapping (included in `PVEAdmin`).
  - `Datastore.AllocateTemplate` on the image datastore (included in `PVEAdmin`).
  - `Sys.AccessNetwork` on the node, so Proxmox can download the cloud image. **Not in `PVEAdmin`**; the only alternative Proxmox accepts is `Sys.Audit` + `Sys.Modify` on `/`, which is much broader. Grant it with a small custom role:

    ```bash
    pveum role add TerraformDownload -privs "Sys.AccessNetwork"
    pveum acl modify /nodes/<node> --tokens '<user>@<realm>!<tokenid>' --roles TerraformDownload
    # privilege-separated token (privsep 1): the user needs it too
    pveum acl modify /nodes/<node> --users <user>@<realm> --roles TerraformDownload
    ```

  See the "Required permissions" of [`download-url`](https://pve.proxmox.com/pve-docs/api-viewer/#/nodes/{node}/storage/{storage}/download-url) and the [bpg download file docs](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/download_file).

## Setup

```bash
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform plan
terraform apply
```

The VM comes up with SSH only. The software is installed by hand inside the VM after `terraform apply`:

1. **Enable non-free sources:** add `contrib non-free non-free-firmware` to the components in `/etc/apt/sources.list.d/debian.sources`, then run `sudo apt update`.
2. **Models disk:** format the `scsi1` disk and mount it where Unsloth Studio keeps its model cache. Use the by-id path: the kernel's `sda`/`sdb` letters don't follow the Proxmox `scsi0`/`scsi1` order, and the models disk may well be `sda`. Check it first with `ls -l /dev/disk/by-id/ | grep drive-scsi1`.

   ```bash
   sudo mkfs.ext4 -L models /dev/disk/by-id/scsi-0QEMU_QEMU_HARDDISK_drive-scsi1
   sudo mkdir -p /var/lib/models
   echo 'LABEL=models /var/lib/models ext4 defaults,discard,nofail 0 2' | sudo tee -a /etc/fstab
   sudo systemctl daemon-reload && sudo mount -a
   ```

3. **NVIDIA driver:** first `sudo apt full-upgrade -y` and reboot, so the module is built for the newest kernel. Then `sudo apt install -y linux-headers-cloud-amd64 nvidia-driver firmware-misc-nonfree` and reboot again. `nvidia-smi` should list the GPU.
4. **Docker:** install [Docker Engine](https://docs.docker.com/engine/install/debian/). No container uses the GPU, so the NVIDIA Container Toolkit isn't needed.
5. **Unsloth Studio:** install it natively — it's llama.cpp under the hood: `curl -fsSL https://unsloth.ai/install.sh | sh`. Run it with the user unit from the [agent loop](../../../automation/agent-loop/README.md#setup) (step 2), which listens on all interfaces, port `8888`. The API docs recommend `--disable-tools` when it's exposed. The API is OpenAI-compatible at `http://localhost:8888/v1`, keyed with a Bearer token you make in Studio (avatar → Settings → API), shown once.

   Models download to the Hugging Face cache, `~/.cache/huggingface/hub` by default (`HF_HOME`/`HF_HUB_CACHE` override it). Keep them on the models disk:

   ```bash
   sudo mkdir -p /var/lib/models/huggingface && sudo chown <admin-user>: /var/lib/models/huggingface
   ln -s /var/lib/models/huggingface ~/.cache/huggingface
   ```

   Do this before the first download. Load models with a `q4_0` KV cache so long contexts stay on the GPU; Hermes needs 64k or more context.
6. **Firewall:** keep SSH to the LAN and the WireGuard VPN, and Studio (which has API keys) LAN-only, with UFW. Allow SSH first, or `enable` locks you out:

   ```bash
   sudo apt install -y ufw
   sudo ufw allow from <lan-subnet> to any port 22 proto tcp     # e.g. 172.20.50.0/24
   sudo ufw allow from <vpn-subnet> to any port 22 proto tcp     # WireGuard clients, arriving via the router
   sudo ufw allow from <lan-subnet> to any port 8888 proto tcp   # e.g. 172.20.50.0/24
   sudo ufw enable
   sudo ufw status verbose
   ```

7. **Hermes Agent:** install it natively as the admin user (not root) with the [official installer](https://hermesagent.com/docs/getting-started/installation): `curl -fsSL https://hermesagent.com/install.sh | bash` (it clones `NousResearch/hermes-agent` from GitHub), then `source ~/.bashrc`. In the setup wizard (or later with `hermes model`), choose **Custom endpoint**, URL `http://localhost:8888/v1`, the Studio API key, and the model name. `~/.hermes/config.yaml` should end up with:

   ```yaml
   model:
     default: <model>          # the id Studio's /v1/models reports
     provider: custom
     base_url: http://localhost:8888/v1
     context_length: <Studio's loaded context>   # must match the context Studio loads the model with
   ```

   Start it with `hermes`.

## Configuration

Variables are documented in [`variables.tf`](./variables.tf), and [`terraform.tfvars.example`](./terraform.tfvars.example) shows which ones to set. The CPU type is `host` and ballooning is off.

## Routing & Ports

- `22/tcp`: SSH, from the LAN and the WireGuard VPN's client subnet only (Setup step 6).
- `8888/tcp`: Unsloth Studio API. UFW allows it from the LAN subnet only (Setup step 6).

## Data & Backups

- **Boot disk** (`scsi0`): OS, the repo clone, and Hermes Agent (`~/.hermes/`: config, `.env` secrets, skills, logs). Covered by vzdump.
- **Models disk** (`scsi1`, mounted at `/var/lib/models`): the Hugging Face cache with the downloaded models (`~/.cache/huggingface` symlinks to it). Left out of vzdump by default, since models can be downloaded again; set `models_disk_backup = true` if you want them backed up.
- **Terraform state** is local in this folder and gitignored.

## Troubleshooting

- **VM won't start, mapping error:** the token needs `Mapping.Use`, and the mapping must exist on `node_name`.
- **Image download fails with a content type error:** the image datastore is missing the `import` content type.
- **Image download fails with `HTTP 403 ... Permission check failed` (GetQueryURLMetadata):** the token lacks `Sys.AccessNetwork` on the node (see Prerequisites).
- **`nvidia-smi` reports no devices:** check `lspci -nnk | grep -A3 NVIDIA` in the guest and confirm vfio still owns the card on the host.
- **Apply hangs at "waiting for agent":** `qemu_agent_enabled` is `true`, but the agent isn't installed in the guest.
- **Hermes rejects the model or loses track of long tasks:** Unsloth Studio is serving a short context. Set the context when loading the model in Studio; it has to match Hermes's `context_length`.
- **Generation is slow:** part of the model runs on the CPU, so it's in system RAM. Load with a `q4_0` KV cache, use a smaller context, or pick a smaller model.
