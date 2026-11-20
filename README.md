# eibnetmux

eibnetmux is a KNXnet/IP (EIBnet/IP) tunnelling multiplexer. It holds one tunnelling connection to a KNX IP
interface and shares it with many clients at the same time, for example ETS, openHAB and command-line tools.
This helps with KNX IP interfaces that accept only one or a few tunnelling connections.

Clients can connect through:
- a KNXnet/IP tunnelling server (`-s`, UDP 3671), for ETS, openHAB/Calimero and other KNXnet/IP clients;
- eibnetmux's own TCP protocol (`-t`, port 4390) and Unix socket (`-u`), used by the C client library
  `libeibnetmux` and the PHP client in `client_lib/`;
- an eibd-compatible server (`-e`).

## About this fork

This is a maintained fork of **eibnetmux 2.0.3** by **Urs Zurbuchen** (2006–2009). The original project is on
SourceForge: <https://sourceforge.net/projects/eibnetmux/>. Other code in the original release, kept unchanged
here: `eibnetmux/include/eibtypes.h` from the EIBD client library by Martin Koegler, and
`eibnetmux/dhm_genprime.c`, which contains code by Christophe Devine.

The repository history starts with the unchanged 2.0.3 release (tag `v2.0.3`), followed by one commit per change.
The fork's changes are by Espen Hatleskog (2026).

## Changes since 2.0.3 (summary)

See [CHANGES.md](CHANGES.md) for the per-version changelog and [docs/TECHNICAL.md](docs/TECHNICAL.md) for the
details.

- **2.0.4:** builds on current Debian-based systems without external libraries. GNU Pth is replaced by POSIX
  threads (through a compatibility layer that keeps Pth's cooperative semantics), zLogger by a built-in logger,
  and PolarSSL is dropped. Autotools are updated, and several bugs are fixed (unaligned packed-struct writes, a
  crash without `/etc/protocols`, a duplicated bus forwarder, unchecked channel ids). Adds optional strict
  KNXnet/IP frame order and sequence handling, and `--log_dest=stderr` for systemd.
- **2.0.5 / 2.0.6:** KNXnet/IP NAT mode ("route back", HPAI 0.0.0.0:0), so that ETS with "NAT" ticked and
  Calimero with `useNAT=true` can connect.
- **2.0.7:** cEMI device management (M_PropRead/M_PropWrite) for ETS's connection test, answered with the
  correct sequence counter and without blocking the receiver.
- **2.0.8:** channel owner check. Frames for a tunnelling channel are only accepted from the client that owns it.
- **2.0.9:** transport connection ownership. ETS's point-to-point sessions to a device are no longer copied to
  other clients, and replies from the device go only to the client that opened the session.
- **2.0.10:** a forwarder fix (lost wake-ups delayed single frames by up to 5 s). A T_Connect to a device that
  another client is connected to is rejected at once. Owners are released after 6 s idle, the owner table has no
  fixed size, and rejected frames are logged as rate-limited warnings.
- **2.0.11:** strict KNXnet/IP tunnelling handling is always on. The option `-X` / `--strict_eibnet` was removed.

## Building

Requirements: a C compiler, make, autoconf, automake, libtool (for example `build-essential autoconf automake
libtool` on Debian). No other libraries are needed. `ldd eibnetmux` shows only the C library.

```bash
autoreconf -fi
./configure            # --prefix=/usr/local by default
make
sudo make install && sudo ldconfig
```

This installs `eibnetmux`, the C client library `libeibnetmux` with its headers and `libeibnetmux.pc`, and the man
pages. `./configure --help` lists the options (for example `--enable-clientonly`).
The command-line tools (`eibread`, `eibcommand`, `eibtrace`, ...) are part of the separate eibnetmux client
samples package and build against the installed `libeibnetmux`.

The fork has been built and run on Debian 12 and 13 (x86_64; arm64 under emulation) and on Raspberry Pi OS
(32-bit armhf), there against a real KNX IP interface with ETS and openHAB connected through eibnetmux.

## Running

```bash
eibnetmux -s -t --log_level=60 --log_dest=stderr 192.168.1.10
```

`192.168.1.10` is the address of the KNX IP interface (optionally `host:port`; the default port is 3671).
`-s` starts the KNXnet/IP server on UDP 3671 and `-t` the TCP server on port 4390. Both listen on all
interfaces unless an address is given, for example `--eib_server=192.168.1.20:3671` or
`--tcp_server=127.0.0.1:4390` (optional arguments must be attached with `=`). `--log_level=60` logs warnings,
errors, critical and fatal messages (see [Logging](#logging)). `eibnetmux -h` lists all options; see also
`man eibnetmux`.

### Logging

`-l` / `--log_level=N` sets what is logged, and `-L` / `--log_dest=...` sets where it goes. The level is a
**bitmask**: add up the values of the levels you want. Each value enables exactly one level, not "this level and
everything more severe". `--log_level=4` logs warnings only, but no errors, critical or fatal messages. The
default is 0 (nothing).

| Value | Level |
|---:|---|
| 1 | info (for example client connections) |
| 2 | verbose |
| 4 | warning |
| 8 | error |
| 16 | critical |
| 32 | fatal |
| 64 | user |
| 128 | debug |
| 256 | trace EIBnet/IP client (tunnel to the KNX interface) |
| 512 | trace EIBnet/IP server |
| 1024 | trace socket server |
| 2048 | trace EIBD server |
| 4096 | memory (only when built with `--enable-memory`) |

Useful values:
- `60` = 4 + 8 + 16 + 32: warnings and everything more severe. Recommended for normal operation.
- `61` = 60 + 1: also info messages, such as clients connecting and disconnecting.
- `767` = 1 to 128 + 512: debugging, including the EIBnet/IP server trace. This is very verbose.

Destinations: `--log_dest=stderr` (for example the systemd journal), `--log_dest=syslog:daemon`,
`--log_dest=file:/var/log/eibnetmux.log` or `--log_dest=udp:host:port`. The default is
`file:/var/log/eibnetmux.log`. `--ring_level` and `--ring_size` control an in-memory ring buffer (debug messages
by default) that is written to the log on `SIGUSR2` and at shutdown.

### systemd

`contrib/eibnetmux.service` runs eibnetmux in the foreground, logs to the journal, stops it with SIGINT (so the
tunnel to the interface is closed cleanly) and restarts it on failure. Edit the interface address in
`ExecStart`, then:

```bash
sudo install -m 644 contrib/eibnetmux.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now eibnetmux
journalctl -u eibnetmux -f
```

When logging to a file instead, `contrib/eibnetmux.logrotate` can be installed as `/etc/logrotate.d/eibnetmux`.

When upgrading from 2.0.4–2.0.10: remove `-X` / `--strict_eibnet` from the unit first. 2.0.11 treats it as an
unknown option and exits.

### Clients

- **ETS:** add a KNXnet/IP tunnelling interface with the eibnetmux host's address and port 3671. NAT mode works.
- **openHAB:** a KNX bridge of `type="TUNNEL"` with `ipAddress` set to the eibnetmux host (for example
  `127.0.0.1` on the same host) and `portNumber=3671`. See [docs/TECHNICAL.md](docs/TECHNICAL.md) for an example.

## Known limits

- All KNXnet/IP clients share the individual address of eibnetmux's single tunnel to the interface. A pool of
  separate addresses is not possible with one upstream tunnel.
- A device holds one transport connection at a time. While one client has a point-to-point session to a device,
  another client's T_Connect to that device gets an immediate T_Disconnect. A crashed client's session ends
  after 6 s, or at once when its connection closes.
- L_Data.con for frames from KNXnet/IP clients is generated by eibnetmux right away (always positive). The
  confirmation from the interface is not passed on.
- At most 31 KNXnet/IP client connections.
- Only link-layer tunnelling is supported. A bus monitor connection is only available when built with
  `--enable-busmonitor`, and only while no other client is connected. Routing (multicast), raw tunnelling,
  remote configuration, KNXnet/IP Secure and Tunnelling v2 (TCP) are not supported.
- A device management connection to eibnetmux answers a fixed set of read-only properties. eibnetmux's own
  settings, such as the tunnel address, cannot be changed from ETS.
- Client authentication (it needed PolarSSL) is not available; use `--security=file` and bind the servers to
  specific addresses. With the default settings, anyone who can reach UDP 3671 can program KNX devices.
- While ETS programs devices, other clients doing their own device management (for example openHAB device
  things with `fetch=true`) can interfere. Pause them during larger downloads.

## Tests

`test/` contains a loopback test suite that does not need KNX hardware. It includes a fake KNX IP interface
(`fake_knx_gateway.py`) with a simulated device 1.1.10, ETS-like and openHAB-like KNXnet/IP clients, and checks
for sequence counter handling, channel and transport connection ownership, device management, forwarder
latency and the warning rate limit. For example:

```bash
test/eibserver_test.sh eibnetmux/eibnetmux 20 --nat
test/run_tc.sh eibnetmux/eibnetmux 31
test/run_lat.sh eibnetmux/eibnetmux 4 1000
```

`test/run_test.sh` and `test/stress_test.sh` also need `eibread` and `eibcommand` from the client samples.
See [docs/TECHNICAL.md](docs/TECHNICAL.md#test-harness-loopback-only-it-never-touches-a-knx-installation).

## Licence

eibnetmux is free software, licensed under the GNU General Public License, version 3 or (at your option) any
later version. See [COPYING](COPYING). The original copyright notices in the source files are kept;
`eibnetmux/include/eibtypes.h` is GPL version 2 or later with a linking exception, as stated in that file.
