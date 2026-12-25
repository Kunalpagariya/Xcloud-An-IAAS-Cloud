# Xcloud · Linux desktops in your browser

**Oracle Cloud ARM hosts** — Follow the [native Debian XFCE setup](oracle/README.md) for container desktops. The QEMU instructions below apply to x86 hosts.

Xcloud runs a Linux virtual machine on a host computer and streams its screen to your browser. You can use a mouse and keyboard, leave the console, and return to the same desktop later. Each desktop has its own persistent virtual disk.

![Xcloud desktop library with running and stopped machines](docs/workspace.png)

*Example workspace with sample data. The mountain artwork identifies desktop cards. Open a console to see the actual guest screen.*

**Using an existing Xcloud server?** Start with [your first desktop](#your-first-desktop). You only need a browser and an account.

**Setting up the server yourself?** Follow [host installation](#host-installation). This is a single-host IaaS project for a trusted lab. The repository contains the application. You supply the compute host and a bootable OS image. GitHub Pages cannot run the backend.

## Your first desktop

### 1. Sign in

Ask the person running Xcloud for the server address, your Xcloud username and password, and any sign-in instructions for the guest OS. Open the address in a current desktop browser. Use a physical keyboard and mouse for the best experience. You can manage machines from a phone, though guest keyboard support varies.

![Xcloud sign-in screen](docs/signin.png)

Enter your Xcloud credentials and select **Sign in**. There is no public registration or default password. The host administrator creates accounts. The **Guide** button in the workspace opens a short walkthrough.

### 2. Create a desktop

1. Select **New desktop**.
2. Give it a unique name such as `My first desktop`. Use up to 40 characters. Start with a letter or number.
3. Choose an installed operating system. The host can offer Ubuntu, Debian and Fedora. Only installed templates appear.
4. Select a size. Try Standard for a lightweight desktop or Performance for a heavier graphical environment.
5. Select **Create & open** once. Xcloud creates a disk, starts the VM, and opens its console. The guest may take a few minutes to finish booting.

<img src="docs/create.png" alt="New desktop form with OS and resource options" width="340">

| Size | Virtual CPUs | Memory while running |
| --- | ---: | ---: |
| Standard | 2 | 2 GB |
| Performance | 4 | 4 GB |

Disk capacity comes from the selected template. Private changes consume space on the host as you write files. Each account can have five desktops. Up to four can run at once across this host.

### 3. Use the guest OS

When the console says **Connected**, click inside the screen to focus it. If Linux asks you to sign in, use the guest credentials supplied by the administrator. Your Xcloud password only opens the workspace.

- The expand icon toggles full screen on supported browsers. Press Escape to exit.
- **Ctrl Alt Del** sends that key combination directly to the guest. Its effect depends on the OS.
- **Desktops** returns to your library. The VM keeps running.
- **Reconnect** retries an interrupted connection. If the VM shut down, return to the library and choose **Start & open**.
- Files you save inside the VM stay on its virtual disk. Guest networking is disabled. Websites, package downloads and network shares inside the VM will be unavailable.

**Try this first.** Create a text file in your guest home directory. Save it, shut down from the Linux menu, then start the machine again. Open the file to confirm that you returned to the same disk.

### 4. Know what each action does

| Control | Result |
| --- | --- |
| All / Running / Stopped | Filter your own machines. The visible library refreshes every 15 seconds. |
| Refresh icon | Request the latest power state immediately. |
| Open console | Reconnect to an already running machine. |
| Start & open | Boot a stopped machine from its saved disk. |
| Shut down from inside Linux | Safely close applications and release CPU and memory. Recommended. |
| Power icon / Force off | Stop QEMU after confirmation. Unsaved data can be lost and the guest filesystem may need repair. |
| Trash icon | Permanently delete a stopped machine and its private disk after confirmation. There is no undo. |
| Sign out | Revoke your browser session and close associated consoles. Running machines stay on. |

Save your work before signing out. A session lasts eight hours. Closing a browser tab leaves the guest running and may leave your browser signed in. On a shared computer, use the sign-out icon beside your username.

## Host installation

### Requirements

Use a Linux x86-64 host with Python 3.10+, QEMU, free disk space, and a dedicated unprivileged service account. The commands below target Ubuntu 24.04. Hardware virtualization with KVM is strongly recommended. Xcloud falls back to slower software emulation when the account cannot access `/dev/kvm`.

For a first trial, allow at least 8 GB of host memory and enough free disk space for your installer, base and overlay. Four Performance machines can allocate 16 GB of guest RAM plus overhead. The running-machine limit does not reserve RAM or enforce disk quotas.

### 1. Install the application

Run as the account that will own the VMs. Use sudo only for system package installation. Choose a short, permanent installation path because Unix socket paths are limited and overlays reference absolute template paths.

```sh
sudo apt update
sudo apt install -y git curl python3-venv qemu-system-x86 qemu-utils qemu-system-gui
git clone --branch feature/browser-desktops https://github.com/Kunalpagariya/Xcloud-An-IAAS-Cloud.git xcloud
cd xcloud
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
sh setup-client.sh
mkdir -p images
```

The client script downloads noVNC 1.6.0, verifies the archive checksum and installs it under `novnc/`. The browser loads these files from Xcloud. No external JavaScript service is required at runtime.

### 2. Install at least one desktop image

**Option A — Install from an ISO on a graphical host.** Obtain a trusted x86-64 Linux desktop installer that supports an offline BIOS installation. Verify it with the distributor's instructions. A lightweight Debian desktop is a good starting point. Use your actual absolute ISO path.

```sh
sh prepare-image.sh debian /absolute/path/to/debian-desktop.iso
```

1. The helper makes a new 40 GB sparse virtual disk and opens a local QEMU window with 4 GB RAM. Choose the installer and install a graphical desktop onto that virtual disk.
2. The installer has no network. Skip network mirrors and online updates. Use a full offline installer if the required packages are missing.
3. Configure a guest account according to your lab policy. Leave personal files, credentials, SSH keys, and saved browser sessions out of the template. Every clone inherits the base contents.
4. Finish installation and reboot or shut down. The helper opens a second window without the ISO. Verify that the installed desktop boots and accepts keyboard and mouse input.
5. Shut down cleanly inside Linux. Answer `y` in the terminal only after the guest has exited. The helper publishes `images/debian.qcow2`. An interrupted installation stays unpublished as `images/debian.installing`. Inspect it before moving it aside or restarting.

**Option B — Import an existing image on a headless host.** Use a trusted, standalone QCOW2 image with an installed graphical desktop, legacy BIOS boot, virtio disk support and a working local login. Many cloud server images only have a serial terminal and require cloud-init. They will not provide a ready desktop here.

```sh
qemu-img info /absolute/path/to/desktop.qcow2
# Confirm qcow2 format, no backing file, and a new destination name.
test ! -e images/ubuntu.qcow2 && install -m 400 /absolute/path/to/desktop.qcow2 images/ubuntu.qcow2
```

The recognized filenames are `images/ubuntu.qcow2`, `images/debian.qcow2` and `images/fedora.qcow2`. Use the matching OS name. Keep each published base immutable and in place for the lifetime of its clones. Replacing a base underneath existing disks can corrupt them.

### 3. Create an account and start Xcloud

```sh
python server.py add-user alex
python server.py
```

Choose a unique password of at least 12 characters at the hidden prompts. Replace `alex` with your preferred username. Run the account command again with a different name for each person.

On the host, open [http://127.0.0.1:8080](http://127.0.0.1:8080). Use that exact address because the server checks the browser's host and origin. Sign in and follow [your first desktop](#your-first-desktop).

For a private trial on another computer, run this on your **client** computer and leave the terminal open. Replace the SSH login and hostname with your own.

```sh
ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 user@your-host
```

Open the same loopback address on your client. The tunnel carries HTTP and WebSocket traffic. Never expose a VNC port.

### 4. Stop and restart the service

Shut down each guest cleanly first. Press Ctrl+C in the server terminal. Stopping the service terminates remaining VMs and can lose unsaved guest work. Later, return to the checkout and run:

```sh
. .venv/bin/activate
python server.py
```

Machines remain in the library until deleted. Start them manually after a service restart. Run only one server process for this state directory.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Cannot sign in | Verify the server address and username with the administrator. Wait a minute after repeated failures. Guest and Xcloud accounts are separate. |
| No images or setup guide appears | Check both QEMU executables are on PATH and a matching QCOW2 base is readable in `images/`. Refresh the library. |
| Origin mismatch or 403 | Use the exact configured scheme, host and port. Avoid swapping localhost and 127.0.0.1. |
| Console unavailable | Run `sh setup-client.sh` before starting the service. Use localhost or HTTPS. Check WebSocket forwarding on any proxy. |
| Connected but no desktop | Allow time for boot. Verify the template has a GUI, supports BIOS and virtio, and boots without installation media. |
| Boot is very slow | Check virtualization support and the service account's read/write permissions on `/dev/kvm`. |
| VM failed to start | Check terminal logs, host RAM, free disk, image permissions, and the installation path length. Check for surviving QEMU processes after an abnormal shutdown. |
| Host limit reached | Shut down unused guests from inside Linux or ask the administrator about capacity. |
| Disconnect after several hours | Return to the library, sign in again and reopen the console. |

## Architecture and operating limits

```text
Browser  ── HTTP + same-origin WebSocket ──► aiohttp server
                                              ├── SQLite users, sessions and inventory
                                              ├── QEMU process per running VM
                                              └── private Unix VNC socket ──► guest display
Guest disk = immutable QCOW2 template + private writable overlay
```

- [server.py](server.py) hashes passwords with Argon2id. A random session ID is stored in an HttpOnly, SameSite=Strict cookie. SQLite stores its digest and expiry. HTTPS origins add Secure. Login attempts are limited per connecting address.
- Every machine operation and WebSocket upgrade checks ownership. The relay selects the local socket from the owned ID. No password, console token or VNC host is passed in a URL. Signing out closes that session's active connections.
- [machines.py](machines.py) starts QEMU without shell commands, uses isolated disk overlays, and disables guest NICs. [web/](web/) contains the responsive client. [noVNC](https://github.com/novnc/noVNC/tree/v1.6.0) supplies the browser RFB implementation under its own licenses.
- Back up the entire private `state/` directory and all matching `images/` together while guests and service are stopped. Protect those backups as sensitive. Session records and user disks are inside. Preserve absolute base paths on restore.
- For a trusted shared deployment behind a TLS reverse proxy, set `XCLOUD_ORIGIN=https://cloud.example.org` to the exact external origin without a trailing slash. Preserve Host and Origin, forward WebSocket upgrades, and proxy only to loopback. The login limiter groups connections by peer, so a proxy may share one limit across users.
- This build is intended for trusted users on a single host. Guests share a host service account. There is no hardened tenant sandbox, encrypted volume management, automatic guest credential provisioning, per-user disk quota, scheduler, or high availability. Do not expose it as a public multi-tenant cloud.

### Migration from the old CGI version

This branch replaces the web root and Python CGI scripts with a standalone application. It does not migrate MariaDB accounts, existing VMs, or the old storage and software service pages. Keep any old deployment separate, retire exposed credentials and provision fresh accounts. Never serve the project root as a static directory.

### Run the tests

After installing dependencies and the client, run `python -m unittest -v`. Tests cover sign-in, expiry, ownership, invalid requests, disk lifecycle handling, WebSocket origin checks, binary relay and logout. With QEMU installed, an extra test boots firmware against a blank test disk twice and checks the VNC greeting. That test requires no OS download. Use the save-and-reopen exercise above to validate your actual desktop image.
