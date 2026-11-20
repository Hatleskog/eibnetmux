# eibnetmux

eibnetmux is a KNXnet/IP (EIBnet/IP) tunnelling multiplexer. It holds one tunnelling connection to a KNX IP
interface and shares it with many clients at the same time, for example ETS, openHAB and command-line tools.
This helps with KNX IP interfaces that accept only one or a few tunnelling connections.

Clients can connect through:
- a KNXnet/IP tunnelling server (`-s`, UDP 3671), for ETS, openHAB/Calimero and other KNXnet/IP clients;
- eibnetmux's own protocol over TCP (`-t`, port 4390), used by the C client library `libeibnetmux`, the
  client samples (`eibread`, `eibcommand`, `eibstatus`, ...) and the PHP client. The same protocol is also
  available on a Unix socket (`-u`) for your own clients; the client libraries connect over TCP only;
- an eibd-compatible server (`-e`).

## About this fork

This is a maintained fork of **eibnetmux 2.0.3** by **Urs Zurbuchen** (2006–2009). The original project is on
SourceForge: <https://sourceforge.net/projects/eibnetmux/>. Other code in the original release, kept unchanged
here: `eibnetmux/include/eibtypes.h` from the EIBD client library by Martin Koegler. The client samples in
`client_samples/` are from Urs Zurbuchen's separate package eibnetmuxclientsamples (1.7.1 on SourceForge).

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
- **2.0.12:** named log levels (`--log_level=warning`; numbers still work), `-h` / `--help`, a working `-A`,
  corrected help text and man pages, and a security file parser that no longer crashes on a missing or invalid
  mask, address or type. Security file: clients that match no rule are denied once a section has rules, the Unix
  socket is checked (as 127.0.0.1), and `SIGHUP` / `systemctl reload` re-reads the file and closes existing
  connections that the new rules deny. The management commands need the new `[clients]` type `admin`,
  `maxauth: deny` refuses a whole server, device management needs `allow`, and eibd rights follow a reload.
- **2.0.13:** `-i` / `-g` with an unknown user or group name stop start-up with an error (exit status 255)
  instead of silently running as root. The client samples (`eibread`, `eibcommand`, `eibstatus`, ...) are now
  part of the source tree (`client_samples/`) and are built and installed with eibnetmux. Build clean-up: the
  PHP library installs to `--with-php-dir` (default `DATADIR/php`), `libeibnetmux.pc` follows `--libdir`, and
  the PolarSSL and authentication leftovers are gone. Client library: a client refused by the security file
  gets an error instead of being killed by `SIGPIPE`, and `enmx_errormessage()` returns the right text for
  codes -19 to -26. Documentation brought up to date (INSTALL, man pages, security example, webmon marked
  unmaintained).
- **2.0.14:** bug fixes only. DISCONNECT_REQUEST had the wrong length (22 instead of 16 bytes), so KNX IP
  interfaces ignored it and kept the tunnel until its timeout (a quick restart could then fail with "no more
  connections"). A receive buffer leaked for every tunnelling request that is not forwarded (for example ETS's
  M_PropRead.req). The connection id roll-over after 2^32 connections is fixed.
- **2.0.15:** bug fixes only (from eibnetmux_light 1.0.1). KNXnet/IP clients on channel 8 and above got no
  frames from the bus; short or malformed packets could write or read past heap buffers; frames over 64 bytes
  were dropped; unknown connection types were accepted. Fatal errors and a busy KNXnet/IP port now end the
  process with exit status 1; a frame not acknowledged after 3 attempts now ends the connection with a
  DISCONNECT_REQUEST.

## Building

Requirements: a C compiler, make, autoconf, automake, libtool (for example `build-essential autoconf automake
libtool` on Debian). No other libraries are needed. `ldd eibnetmux` shows only the C library.

```bash
autoreconf -fi         # only in a git checkout; a release tarball already contains configure
./configure            # --prefix=/usr/local by default
make
sudo make install && sudo ldconfig
```

This installs `eibnetmux`, the C client library `libeibnetmux` with its header `eibnetmux/enmx_lib.h` and
`libeibnetmux.pc`, the client samples (see [Client samples](#client-samples)) and the man pages.
[INSTALL](INSTALL) describes all `./configure` options (`--enable-clientonly`, `--disable-samples`,
`--enable-busmonitor`, ...), `DESTDIR` and the PHP library.

Your own programs include `<eibnetmux/enmx_lib.h>` and link with `pkg-config --cflags --libs libeibnetmux`
(or `-leibnetmux -lm`).

The fork has been built and run on Debian 12 and 13 (x86_64; arm64 under emulation) and on Raspberry Pi OS
(32-bit armhf), there against a real KNX IP interface with ETS and openHAB connected through eibnetmux.

## Running

```bash
eibnetmux -s -t --log_level=warning --log_dest=stderr 192.168.1.10
```

`192.168.1.10` is the address of the KNX IP interface (optionally `host:port`; the default port is 3671).
`-s` starts the KNXnet/IP server on UDP 3671 and `-t` the TCP server on port 4390. Both listen on all
interfaces unless an address is given, for example `--eib_server=192.168.1.20:3671` or
`--tcp_server=127.0.0.1:4390`. `--log_level=warning` logs warnings, errors, critical and fatal messages (see
[Logging](#logging)). `eibnetmux -h` lists all options; see also `man eibnetmux`.

### Command-line options

```
eibnetmux [options] hostname[:port]
```

`hostname[:port]` (the KNX IP interface) is required. All servers are off unless switched on. The optional
arguments of `-s`, `-t`, `-u` and `-e` must be attached: with `=` to the long option
(`--eib_server=192.168.1.20:3671`, `--eib_server=:3672` to change only the port) and directly, without `=`, to
the short option (`-s192.168.1.20`, `-s:3672`). With a space in between, the value is not taken as the argument.
A value without `:` is an address, so `--eib_server=3672` does not change the port.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `-s`, `--eib_server` | `[=[ip][:port]]` | off; `0.0.0.0:3671` | KNXnet/IP tunnelling server (ETS, openHAB/Calimero, other KNXnet/IP clients) |
| `-t`, `--tcp_server` | `[=[ip][:port]]` | off; `0.0.0.0:4390` | eibnetmux TCP server (`libeibnetmux`, PHP client, `eibread`/`eibcommand`) |
| `-u`, `--unix_server` | `[=path]` | off; `/tmp/eibnetmux` | the same protocol on a Unix socket |
| `-e`, `--eibd_server` | `[=[ip][:port]]` | off; `0.0.0.0:6720` | eibd-compatible TCP server, see [EIBD server](#eibd-server) |
| `-c`, `--maxsocketclients` | `=number` | 20 | maximum number of TCP + Unix socket clients |
| `-l`, `--log_level` | `=level` | nothing | what is logged, see [Logging](#logging) |
| `-L`, `--log_dest` | `=destination` | `file:/var/log/eibnetmux.log` | `stderr`, `file:path`, `syslog:facility` or `udp:host:port` |
| `-r`, `--ring_level` | `=level` | 128 (debug) | levels kept in the in-memory ring buffer (same syntax as `--log_level`) |
| `-R`, `--ring_size` | `=kilobytes` | 32 | size of the ring buffer |
| `-d`, `--daemon` | | off | run in the background; not with systemd (the unit in `contrib/` runs in the foreground) |
| `-p`, `--pidfile` | `=file` | none | write the process id (after `-d`, before `-i`/`-g` take effect) |
| `-i`, `--user` | `=name\|uid` | unchanged | switch to this user (after the pid file is written, before the servers start); an unknown name is an error |
| `-g`, `--group` | `=name\|gid` | unchanged | switch to this group (before the user); an unknown name is an error |
| `-S`, `--security` | `=file` | none | security file, see [Security file](#security-file) |
| `-A`, `--address` | `=ip` | from the routing table | own IPv4 address put into the KNXnet/IP packets (tunnel to the interface and replies to clients), for hosts with several addresses |
| `-Q`, `--dump` | | | print the parsed configuration (including the security rules) and exit |
| `-V`, `--version` | | | print the version and exit; this fork prints `(no authentication support)` |
| `-h`, `--help` | | | print the usage and exit with status 0 |

Syslog facilities: `user`, `mail`, `daemon`, `auth`, `lpr`, `news`, `uucp`, `cron`, `authpriv`, `ftp`. An unknown
option, a missing `hostname`, an invalid log level, an invalid `-A` address or an unknown user or group for
`-i` / `-g` prints a message and the usage and exits with status 255, before any server is started.

Without `-i` / `-g`, eibnetmux keeps running as the user that started it (root under the systemd unit), as
before. Up to 2.0.12 an unknown name for `-i` or `-g` was silently ignored, so eibnetmux kept running as root;
since 2.0.13 it stops with `Unknown user '...' for -i/--user` (or `Unknown group ...`). A numeric id is taken as
is, even when it has no entry in `/etc/passwd` or `/etc/group`. There is no general configuration file; the only file is the security file (`-S`).

### Logging

`-l` / `--log_level` sets what is logged, and `-L` / `--log_dest` sets where it goes. A level name means that
level and everything more severe:

| Name | Adds bit | Equivalent mask |
|---|---|---:|
| `fatal` | 32 fatal | 32 |
| `critical` | 16 critical | 48 |
| `error` | 8 error | 56 |
| `warning` | 4 warning | 60 |
| `info` | 1 info (for example clients connecting) | 61 |
| `verbose` | 2 verbose | 63 |
| `debug` | 128 debug | 191 |
| `trace` | 256 + 512 + 1024 + 2048, all four trace categories | 4031 |

Single trace categories, to add to a level: `trace-client` (256, the tunnel to the KNX interface),
`trace-server` (512, the KNXnet/IP server), `trace-socket` (1024, the TCP/Unix socket server) and `trace-eibd`
(2048, the EIBD server). `none` logs nothing; this is the default. Names are case-insensitive, and several values
can be combined with `,`.

Examples:

```bash
--log_level=warning                  # recommended for normal operation (= 60)
--log_level=info                     # also clients connecting and disconnecting (= 61)
--log_level=warning,trace-server     # warnings plus the KNXnet/IP server trace (= 572)
--log_level=debug,trace-client       # debugging the tunnel to the interface (= 447)
--log_level=60                       # numbers still work: 60 is the same as warning
```

Numbers are a bitmask, kept for compatibility with older versions and scripts: each bit enables exactly one
level (1 info, 2 verbose, 4 warning, 8 error, 16 critical, 32 fatal, 128 debug, 256/512/1024/2048 trace), so
`--log_level=4` logs warnings but no errors. Names and numbers can be mixed (`warning,256`). Bits 64 ("user") and
4096 ("memory") have no name: no message uses them in this fork. An unknown name is an error: eibnetmux prints
`Invalid log level '...'` with the usage and exits with status 255.

Destinations: `--log_dest=stderr` (for example the systemd journal), `--log_dest=syslog:daemon`,
`--log_dest=file:/var/log/eibnetmux.log` or `--log_dest=udp:host:port`. The default is
`file:/var/log/eibnetmux.log`. `--ring_level` (default 128, debug) and `--ring_size` control an in-memory ring
buffer that is written to the log on `SIGUSR2` (and also at shutdown, but only in a build with
`--enable-memory`).

Level names need eibnetmux 2.0.12 or later. Older versions read `--log_level=warning` as 0 and log nothing; use
`--log_level=60` with them.

### systemd

`contrib/eibnetmux.service` runs eibnetmux in the foreground, logs through syslog (`--log_dest=syslog:daemon`,
which also ends up in the journal; `--log_dest=stderr` works as well), stops it with SIGINT (so the tunnel to the
interface is closed cleanly) and restarts it on failure. Edit the interface address in
`ExecStart`, then:

```bash
sudo install -m 644 contrib/eibnetmux.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now eibnetmux
journalctl -u eibnetmux -f
```

When logging to a file instead, `contrib/eibnetmux.logrotate` can be installed as `/etc/logrotate.d/eibnetmux`.

When upgrading from 2.0.4–2.0.10: remove `-X` / `--strict_eibnet` from the unit first. 2.0.11 and later treat
it as an unknown option and exit. The unit uses `--log_level=warning`, which needs 2.0.12 or later; with an older
binary use `--log_level=60` (an older version reads the name as 0 and logs nothing).

To use a security file, add `--security=/etc/eibnetmux/security.conf` to `ExecStart`. After editing the file,
reload it with `sudo systemctl reload eibnetmux` (the unit's `ExecReload` sends `SIGHUP`).

### Security file

`-S` / `--security=file` restricts which client addresses may use eibnetmux. **Without it, anyone who can reach
a listening server has full access**, including programming KNX devices through UDP 3671 and the management
commands of the TCP/Unix protocol. Bind the servers to specific addresses as well where possible.

**Once a section has at least one rule, a client that matches no rule is denied.** A section that is missing or
empty does not restrict anything.

```
# /etc/eibnetmux/security.conf - example
# 192.168.1.0/24 is the home network, 192.168.1.20 the PC running ETS, 192.168.1.30 a visualisation

[eibnetip]                          # KNXnet/IP tunnelling clients (-s)
allow: 127.0.0.1 / 255.255.255.255         # openHAB on this host (bridge to 127.0.0.1:3671)
allow: 192.168.1.20 / 255.255.255.255      # ETS: everything, including programming devices
read:  192.168.1.30 / 255.255.255.255      # may read group addresses, not write them
write: 192.168.1.0  / 255.255.255.0        # rest of the LAN: group read and write, no device access
                                           # everyone else matches no rule: dropped

[clients]                           # eibnetmux TCP (-t) and Unix socket (-u, checked as 127.0.0.1)
admin: 192.168.1.20 / 255.255.255.255      # eibstatus, log level, tunnel connect/disconnect, closing connections
allow: 127.0.0.1 / 255.255.255.255         # local clients (eibread, eibcommand, ...): normal use only
                                           # everyone else: connection closed

[eibd]                              # eibd-compatible server (-e)
allow: 127.0.0.1 / 255.255.255.255         # everyone else: connection closed
```

openHAB and ETS use KNXnet/IP (`-s`), so they need a rule in `[eibnetip]`; `[clients]` is only for the TCP
protocol (`eibread`, `eibstatus`, webmon, your own `libeibnetmux` programs). The 127.0.0.1 line for openHAB is
`allow` so that openHAB device things with `fetch=true` (individual addressing) work; if openHAB only uses group
addresses, `write` is enough.

```bash
eibnetmux -s -t --log_level=warning --log_dest=stderr --security=/etc/eibnetmux/security.conf 192.168.1.10
eibnetmux -Q --log_dest=stderr --security=/etc/eibnetmux/security.conf 192.168.1.10   # check the file
```

Rules have the form `type: address / mask`, IPv4 only. `#` starts a comment and spaces are ignored. The mask is
a dotted mask (`255.255.255.0`); CIDR notation (`/24`) is not accepted. Without a mask, a rule matches that single
address. Rules are checked in order and **the first matching rule wins**, so put specific addresses before
networks.

| Type | `[eibnetip]` (KNXnet/IP) and `[eibd]` | `[clients]` (TCP and Unix socket) |
|---|---|---|
| `admin` | – (invalid there) | accepted, normal use and the management commands |
| `allow` | everything, including point-to-point frames to devices (ETS programming) and device management connections | accepted, normal use (no management commands) |
| `write` | group read and group write; frames to individual addresses are refused | – |
| `read` | group reads (and read responses); group writes and individual frames are refused | – |
| `deny` | KNXnet/IP: the request is dropped (no CONNECT_RESPONSE); eibd: the connection is closed | the connection is closed |
| no matching rule (section has rules) | same as `deny` | same as `deny` |
| section missing or empty | everyone has full access (still capped by `maxauth`) | everyone is accepted, including the management commands |

`maxauth: allow|write|read|deny` (`all` is the same as `allow`) in `[eibnetip]` or `[eibd]` caps every client of
that server; `maxauth: write` stops even `allow` clients from programming devices. `maxauth: deny` switches the
server off for everyone: KNXnet/IP requests get no answer, eibd connections are closed, as with `deny`.

A KNXnet/IP client that is refused a frame gets the TUNNELLING_ACK status 0x05 (E_NOT_AUTHORIZED), and the
frame does not reach the bus. `read` and `write` limit what a client sends; clients still receive all bus
traffic. A denied or unmatched KNXnet/IP client gets no answer at all, so it cannot open a tunnel and receives
no bus traffic.

A KNXnet/IP device management connection (ETS's connection test, property reads of the interface) needs `allow`
(after `maxauth`). A `write` or `read` client gets a CONNECT_RESPONSE with status 0x22 (E_CONNECTION_TYPE,
"connection type not supported"), which every KNXnet/IP client understands; ETS then reports the interface as
not supporting it. A denied or unmatched client gets no answer, as for tunnelling.

A Unix socket client has no IP address; the `[clients]` rules are applied to it as if it connected from
`127.0.0.1`. The permissions of the socket file still apply as well.

A TCP or Unix socket client that `[clients]` denies is disconnected at once; the client samples then print
`Connect to eibnetmux failed: Unable to register client identifier` (`ENMX_E_REGISTER_CLIENT`). Up to 2.0.12
the client library let such a program die from `SIGPIPE` without a message (exit status 141).

**Management commands** of the TCP/Unix protocol (status report and client list as shown by `eibstatus`,
get/set the log level, get/set the KNXnet/IP `maxauth` level, close a connection, and disconnect or reconnect
eibnetmux's tunnel to the KNX interface, `enmx_mgmt_disconnect()` / `enmx_mgmt_connect()`, which webmon offers as
"Disconnect from bus") need an `admin` rule once
`[clients]` has rules. Other clients get the error `E_UNAUTHORISED` (`ENMX_E_UNAUTHORISED`, -12, in the C
library) and stay connected; normal use (group reads/writes, monitoring) is not affected. Without `-S`, or with an
empty `[clients]` section, every client can use them, as before. The check is made for each command, so a
reload applies to open connections at once.

Refused requests are logged at level `verbose`, for example `Blocked request from 192.168.1.99:50123 (no matching
rule)` or `(rule 4)`.

**Reload:** `SIGHUP` (`systemctl reload eibnetmux`) or `SIGUSR1` re-reads the file. The new file replaces the
current rules completely, including `maxauth` (a removed `maxauth` line means `allow` again, and it also resets a
level set with the management command) and the default: a section that becomes empty is open again, a section
that gets its first rule denies unmatched clients from then on. New requests are checked against the new rules
at once. Existing connections are checked again:
- KNXnet/IP: a tunnel whose client is now denied is closed with a DISCONNECT_REQUEST. The other clients' rights
  follow the new rules at once, because every frame is checked.
- KNXnet/IP device management: a connection whose client no longer has `allow` is closed with a
  DISCONNECT_REQUEST.
- eibd: a connection whose client is now denied (or `maxauth: deny`) is closed. The others get the new rights at
  once, for example `write` -> `read`: the next group write is refused, reads still work.
- TCP and Unix socket: a connection whose client is now denied is closed; the others stay open, and `admin`
  is checked again at the next management command.

These are logged at level `info`, for example `Connection 8 from 192.168.1.99 closed: not allowed by the reloaded
security rules` or `Connection 3 from 192.168.1.30: rights changed from write to read by the reloaded security
rules`.

An invalid line (unknown type, invalid address or mask) makes the whole file invalid: at start-up eibnetmux logs
the line and exits; on reload it keeps the current rules and connections (`Error in new security definitions -
keeping current set`). Lines in the old `[users]`, `[authorisations]` and `[dhm]` sections are ignored with a
warning; see [Removed compared to the original](#removed-compared-to-the-original).

### Signals

| Signal | Effect |
|---|---|
| `SIGINT`, `SIGTERM` | clean shutdown: the tunnel to the KNX interface is disconnected (the systemd unit uses `SIGINT`) |
| `SIGHUP`, `SIGUSR1` | re-read the security file (`-S`); see [Security file](#security-file) for what happens to existing connections. Nothing else is reloaded (the log file is not reopened). Without `-S` the signal is logged and ignored. `systemctl reload eibnetmux` sends `SIGHUP`. |
| `SIGUSR2` | write the debug ring buffer to the log; also writes a thread state dump `pth_state.dmp` to the current directory (`/` under systemd) |

Up to 2.0.11, `SIGHUP` was not handled and terminated eibnetmux (exit status 129); `SIGUSR1` was the only reload
signal and still works.

### EIBD server

`-e` / `--eibd_server` (TCP port 6720 by default) speaks a subset of the eibd/knxd client protocol, so that some
eibd clients can use eibnetmux directly. Supported: `EIB_OPEN_GROUPCON` with `EIB_GROUP_PACKET`,
`EIB_OPEN_T_GROUP` and `EIB_OPEN_T_BROADCAST` with `EIB_APDU_PACKET`, `EIB_OPEN_VBUSMONITOR` and
`EIB_RESET_CONNECTION`. The (non-virtual) bus monitor, device management and cache requests are answered with
`EIB_PROCESSING_ERROR`, all other requests (for example `EIB_OPEN_T_CONNECTION`) with `EIB_INVALID_REQUEST`.
Access is controlled by the `[eibd]` section of the security file. In this fork only connection handling and the
`[eibd]` rules have been tested; for full knxd client compatibility, use knxd.

### Loopback

When the `hostname` is eibnetmux's own KNXnet/IP server (for example
`eibnetmux --eib_server=127.0.0.1:3671 127.0.0.1:3671`, no KNX interface), eibnetmux connects to itself and logs
`Tunnelling connection established, looping back to myself`. In this fork (2.0.11 behaves the same) the
KNXnet/IP clients' frames are then acknowledged with status 0x27 (E_KNX_CONNECTION), so loopback mode is not
useful as a test setup. The test suite uses `test/fake_knx_gateway.py`, a simulated KNX IP interface, instead.

### Clients

- **ETS:** add a KNXnet/IP tunnelling interface with the eibnetmux host's address and port 3671. NAT mode works.
- **openHAB:** a KNX bridge of `type="TUNNEL"` with `ipAddress` set to the eibnetmux host (for example
  `127.0.0.1` on the same host) and `portNumber=3671`. See [docs/TECHNICAL.md](docs/TECHNICAL.md) for an example.
  With a security file, openHAB's address needs a rule in `[eibnetip]` (see the example above).

### Client samples

`client_samples/` contains Urs Zurbuchen's command-line clients for eibnetmux's TCP protocol (formerly the
separate package eibnetmuxclientsamples 1.7.1). They are built with eibnetmux against the in-tree
`libeibnetmux` (`./configure --disable-samples` turns them off, `--enable-clientonly` builds only the library) and
installed to `$(bindir)`:

| Program | Purpose |
|---|---|
| `eibread` | read group addresses (`eibread -s 127.0.0.1:4390 1/2/3`) |
| `eibcommand` | write a group address (`eibcommand -s 127.0.0.1:4390 1/2/4 1 1`: EIS type 1, value 1) |
| `eibmultiread` | read several group addresses |
| `eibtrace` | show bus traffic (`eibtrace 127.0.0.1:4390`) |
| `eibstatus` | status report and client list (`eibstatus 127.0.0.1:4390`; a management command: needs `admin` once `[clients]` has rules) |
| `readmemory`, `writememory`, `resetdevice` | memory read/write and restart of a device (point-to-point) |

`decode`, `firereads` and `search` are built but not installed. A program started with wrong arguments prints its
usage. `eibtrace` and `eibstatus` take the server as an argument, the others with `-s host:port`; without a server
they search for an eibnetmux server on the network first. Their `-u user` option is the old login and is not
supported (the login fails; see [Removed compared to the original](#removed-compared-to-the-original)). The `php/`
directory has three examples for the legacy PHP library. All samples connect over TCP (`-t`), not the Unix socket.
See [client_samples/README.md](client_samples/README.md).

### PHP library and webmon (legacy)

`client_lib/php/eibnetmux.php` is the original PHP client library, kept unchanged and not tested in this fork.
`./configure --enable-php` installs it to `--with-php-dir=DIR` (default `DATADIR/php`, for example
`/usr/local/share/php`; Debian's PHP looks in `/usr/share/php`). Do not call its `authenticate()`; see
[Removed compared to the original](#removed-compared-to-the-original).

`webmon/` is the original web status page (PHP). It is **unmaintained**: it is not installed, not tested and has
known bugs. It uses the management commands, including "Disconnect from bus". If you use it, run eibnetmux with
`-S` and give only the web server's address `admin` in `[clients]`: without `-S` (or with an empty `[clients]`
section) anyone who can reach eibnetmux's TCP port can use the management commands, and anyone who can open the
web page can disconnect eibnetmux from the KNX bus. See [webmon/README.md](webmon/README.md).

## Removed compared to the original

Compared to eibnetmux 2.0.3 as released on SourceForge, this fork does not have:

- **Client authentication.** In 2.0.3, socket clients could log in with a user name and password
  (`[users]` and `[authorisations]` in the security file, Diffie-Hellman key exchange with the prime from
  `[dhm]`), and the helper programs `eibnetmux_hash` (password hashes) and `eibnetmux_dhm` (prime generation)
  were built. All of this was only compiled in when PolarSSL was found, and it needs the old PolarSSL API.
  PolarSSL was renamed Mbed TLS in 2015 with an incompatible API and is not packaged by current Debian
  releases, so since 2.0.4 eibnetmux is always built without authentication (`eibnetmux -V` prints
  `(no authentication support)`). The helper sources `hasher.c` and `dhm_genprime.c`, their man pages
  `eibnetmux_hash(1)` and `eibnetmux_dhm(1)` and `m4_macros/polarssl.m4` were deleted in 2.0.13 (they are in the
  history, tag `v2.0.3`); the remaining code under `WITH_AUTHENTICATION` is never compiled. Lines in `[users]`,
  `[authorisations]` and `[dhm]` are
  ignored with a warning. On the client side, `enmx_auth()` in the C library returns -1 with error
  `ENMX_E_AUTH_UNSUPPORTED` without contacting the server. `authenticate()` in the PHP client still sends the user
  name and password in clear text; eibnetmux answers "unknown command" and the function returns -1, but the
  connection is then out of step, so do not call it. Use the security file's address rules instead.
  The protocol description `doc/eibnetmux_protocol.odt` (from 2.0.3, not updated) still documents the login
  commands `K` (key exchange), `D` (Diffie-Hellman) and `A` (authenticate); eibnetmux answers them with
  `E 0x04` (unknown command). Note also that the management commands described there need `admin` (see
  [Security file](#security-file)).
- **GNU Pth and zLogger** as dependencies: replaced by POSIX threads (with a compatibility layer) and a built-in
  logger in 2.0.4. The C client library's `enmx_pth_*` functions are kept for compatibility.
- **`-X` / `--strict_eibnet`** (added in 2.0.4): removed in 2.0.11, strict KNXnet/IP handling is always on.
- **`-T` / test mode:** the 2.0.3 help text listed `-T`, but the option was never implemented (it was not in the
  option parser). It is no longer listed. Loopback detection is automatic, see [Loopback](#loopback).
- Log bits 64 (user) and 4096 (memory) are still accepted as numbers but no message uses them.

## Known limits

- All KNXnet/IP clients share the individual address of eibnetmux's single tunnel to the interface. A pool of
  separate addresses is not possible with one upstream tunnel.
- A device holds one transport connection at a time. While one client has a point-to-point session to a device,
  another client's T_Connect to that device gets an immediate T_Disconnect. A crashed client's session ends
  after 6 s, or at once when its connection closes.
- L_Data.con for frames from KNXnet/IP clients is generated by eibnetmux right away (always positive). The
  confirmation from the interface is not passed on.
- At most 31 KNXnet/IP client connections and 32 eibd client connections.
- Only link-layer tunnelling is supported. A bus monitor connection is only available when built with
  `--enable-busmonitor`, and only while no other client is connected. Routing (multicast), raw tunnelling,
  remote configuration, KNXnet/IP Secure and Tunnelling v2 (TCP) are not supported.
- A device management connection to eibnetmux answers a fixed set of read-only properties. eibnetmux's own
  settings, such as the tunnel address, cannot be changed from ETS.
- Client authentication is not available (see
  [Removed compared to the original](#removed-compared-to-the-original)); use `--security=file` and bind the
  servers to specific addresses. With the default settings, anyone who can
  reach UDP 3671 can program KNX devices.
- Security file: IPv4 rules with dotted masks only.
- While ETS programs devices, other clients doing their own device management (for example openHAB device
  things with `fetch=true`) can interfere. Pause them during larger downloads.

## Tests

`test/` contains a loopback test suite that does not need KNX hardware. It includes a fake KNX IP interface
(`fake_knx_gateway.py`) with a simulated device 1.1.10, ETS-like and openHAB-like KNXnet/IP clients, and checks
for sequence counter handling, channel and transport connection ownership, device management, forwarder
latency and the warning rate limit. For example:

```bash
test/eibserver_test.sh eibnetmux/eibnetmux 20 --nat
test/run_tc.sh eibnetmux/eibnetmux warning
test/run_lat.sh eibnetmux/eibnetmux 4 1000
```

`test/run_test.sh` and `test/stress_test.sh` also need `eibread` and `eibcommand` from the client samples, for
example `test/run_test.sh eibnetmux/eibnetmux client_samples/eibread client_samples/eibcommand`.
See [docs/TECHNICAL.md](docs/TECHNICAL.md#test-harness-loopback-only-it-never-touches-a-knx-installation).

Option and security checks (2.0.12, `-i` / `-g` checks added in 2.0.13):

```bash
test/options_check.sh eibnetmux/eibnetmux          # log level names and numbers, -h, -V, -A, -i/-g, invalid values
test/security_check.sh eibnetmux/eibnetmux         # -S: allow/write/read/deny, first match, unmatched = deny in all
                                                   # three servers, Unix socket, SIGHUP/SIGUSR1 reload with open
                                                   # connections, empty sections, invalid file, admin and the
                                                   # management commands, eibd rights on reload, device management,
                                                   # maxauth deny; RESULT: PASS/FAIL
test/address_check.sh eibnetmux/eibnetmux -A 127.0.0.2   # own address in the KNXnet/IP packets
test/sighup_check.sh eibnetmux/eibnetmux           # SIGHUP reloads the security file, eibnetmux keeps running
```

Shutdown and memory checks (2.0.14), malformed input (2.0.15):

```bash
test/shutdown_check.sh eibnetmux/eibnetmux         # SIGTERM: valid 16-byte DISCONNECT_REQUEST to gateway and client
test/leak_check.sh eibnetmux/eibnetmux 10000       # not forwarded tunnel frames / device management: RSS stays flat
test/robust_check.sh eibnetmux/eibnetmux           # 10 clients, 100-byte frames, short/malformed packets, fuzz-lite, port in use
```

`security_check.sh` uses the loopback addresses 127.0.0.10–30 and 127.0.1.5 as client addresses (Linux routes
all of 127.0.0.0/8 to the loopback interface). With `EIBSTATUS=client_samples/eibstatus` it also checks
that the C library reports a refused management command as `ENMX_E_UNAUTHORISED`.

## Licence

eibnetmux is free software, licensed under the GNU General Public License, version 3 or (at your option) any
later version. See [COPYING](COPYING). The original copyright notices in the source files are kept;
`eibnetmux/include/eibtypes.h` is GPL version 2 or later with a linking exception, as stated in that file.
