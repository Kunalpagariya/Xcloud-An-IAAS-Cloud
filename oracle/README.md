# Oracle Cloud · ARM desktop setup

Use this path for a private, single-host Debian XFCE workspace. Each desktop is a rootless Podman container sharing the Linux kernel. Only the home folder persists. Guest networking is disabled, and no guest VNC ports are published. This mode uses its own accounts and database under `state/podman/`. The original x86 VM setup remains available separately.

## 1. Prepare a host

Check [Oracle's Always Free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) and your tenancy's existing usage first. In the home region, look for an Always Free eligible VM.Standard.A1.Flex, Ubuntu 24.04 ARM64 platform image, up to 2 OCPUs and 12 GB RAM, and a 50 GB boot disk. Do not exceed your remaining allowances or use paid extras. If capacity is unavailable, retry later. Free capacity and uninterrupted uptime are not guaranteed.

Use SSH keys and restrict inbound SSH to your own address. Allow outbound package downloads. Keep ports 8080 and 5901 closed to the internet. Sign in as the ordinary Ubuntu user via SSH. Avoid running the service or Podman with sudo.

## 2. Install and verify

On a fresh Ubuntu host with git installed, run the following commands.

```sh
git clone --branch feature/browser-desktops https://github.com/Kunalpagariya/Xcloud-An-IAAS-Cloud.git xcloud
cd xcloud
sh oracle/setup.sh
```

The installer uses sudo for Ubuntu packages. It builds a local desktop image, creates a temporary XFCE desktop twice, checks its VNC greeting and a saved file, removes test data, and writes a user service. Continue only after it reports success.

```sh
XCLOUD_BACKEND=podman .venv/bin/python server.py add-user alex
sudo loginctl enable-linger "$USER"
systemctl --user enable --now xcloud
systemctl --user status xcloud
```

Replace alex with your login and choose a unique password at the prompts. Lingering keeps the user service available when you disconnect.

## 3. Open the workspace

On your own computer, substitute the correct private key path and server address.

```sh
ssh -i /path/to/key -N -L 127.0.0.1:8080:127.0.0.1:8080 ubuntu@SERVER_ADDRESS
```

Keep the tunnel running. Visit [http://127.0.0.1:8080](http://127.0.0.1:8080), sign in and choose **New desktop → Debian XFCE → Standard → Create & open**. Save a file in your home folder, log out from XFCE and use **Start & open** to verify persistence. Two desktops can run concurrently. Performance mode can use both CPUs, so start with Standard.

The tunnel is private. Public exposure requires a separate access and TLS configuration. This build is intended for trusted users only. Watch free space with `df -h` and `podman system df`. To inspect failures, run `journalctl --user -u xcloud -n 80` and `podman ps -a`. Back up the Podman home volumes as well as the database. Deleting a desktop removes its home volume.
