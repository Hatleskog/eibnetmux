# Changes

This fork starts from eibnetmux 2.0.3 (Urs Zurbuchen, 2009). Item numbers such as "(item 13)" refer to
[docs/TECHNICAL.md](docs/TECHNICAL.md), which describes each change in detail. The upstream history before 2.0.4
is in `Changelog`.

## 2.0.12
- Named log levels (item 15): `--log_level` and `--ring_level` accept `fatal`, `critical`, `error`, `warning`,
  `info`, `verbose`, `debug` and `trace` (that level and everything more severe), the single trace categories
  `trace-client`, `trace-server`, `trace-socket` and `trace-eibd`, and `none`. Names are case-insensitive and can
  be combined with `,` (`--log_level=warning,trace-server`). Numbers work as before (`60` = `warning`). An unknown
  name prints an error and the usage and exits with status 255.
- `-h` / `--help` prints the usage and exits 0.
- `-A` / `--address` works: valid addresses were rejected, and on Linux the option had no effect. The address is
  now used in all KNXnet/IP packets; an invalid address is an error.
- Usage text and man pages corrected: `-T` removed (it never existed), `-e` is TCP port 6720, `-c` /
  `--maxsocketclients` (default 20), `-Q` and `-V` documented, how optional arguments are attached, the log level
  names, a SIGNALS section; `eibnetmux_security(5)` rewritten.
- Security file (`-S`, item 15): a rule with a missing or invalid mask (including CIDR such as `/24`), address or
  type, and `maxauth: allow`, crashed eibnetmux. Now a rule without a mask matches the single address, an invalid
  line makes the whole file invalid (start-up fails; a reload keeps the current rules), `maxauth` accepts
  `allow`, and lines in the removed `[users]`, `[authorisations]` and `[dhm]` sections get a clear warning.
- Security file default deny (item 15): once a section has a rule, a client that matches no rule is treated like
  `deny`. In `[eibnetip]` its requests are dropped (no CONNECT_RESPONSE, no tunnel, no bus traffic; before, it
  could connect and receive all bus traffic and only its frames were refused); in `[eibd]` and `[clients]` its
  connection is closed (before, `[clients]` gave it full access and `[eibd]` accepted it). A missing or empty
  section stays open. The "end every section with `deny: 0.0.0.0 / 0.0.0.0`" workaround is no longer needed.
- The Unix socket server (`-u`) is checked against `[clients]` as if the client were 127.0.0.1 (before, it was
  not checked).
- `SIGHUP` reloads the security file, like `SIGUSR1` (which still works); before, `SIGHUP` terminated eibnetmux.
  `contrib/eibnetmux.service` has `ExecReload=/bin/kill -HUP $MAINPID`, so `systemctl reload eibnetmux` works.
- A reload replaces the rules completely: `maxauth` is reset when the line is removed (before, the old value was
  kept), and the default follows the new file (empty section open, section with rules denies unmatched clients).
  Existing connections that the new rules deny are closed (KNXnet/IP: DISCONNECT_REQUEST to the client; eibd,
  TCP, Unix: the connection is closed). A reload without `-S` is logged and ignored (before, it read a NULL path).
- New `[clients]` type `admin` (item 15): the management commands of the TCP/Unix protocol (status, client list,
  get/set log level, get/set `maxauth`, close a connection) need an `admin` rule once `[clients]` has rules;
  `allow` clients get `E_UNAUTHORISED` (`ENMX_E_UNAUTHORISED` in the C library) and stay connected. Before,
  every accepted client could use them. Without `-S` or with an empty `[clients]` nothing changes. Checked per
  command, so a reload applies at once. **Upgrade note:** add `admin: <address>` for hosts that run
  `eibnetmux_status` or change the log level.
- eibd connections get the new rights on reload (for example `write` -> `read`, logged as `rights changed`);
  before, they kept their rights until they reconnected.
- `maxauth: deny` refuses every client of that server like `deny` (KNXnet/IP: no CONNECT_RESPONSE; eibd: the
  connection is closed); before, clients were accepted and only their frames were refused.
- KNXnet/IP device management connections need `allow` (after `maxauth`); `write` / `read` clients get the
  CONNECT_RESPONSE status 0x22 (E_CONNECTION_TYPE), a reload closes connections that lose `allow`, and frames of
  a connection without `allow` are discarded. Before, any accepted client could open one.
- The Unix socket log lines no longer show a `:0` port (`Blocked request from the unix socket (as 127.0.0.1, rule
  2)`).
- `contrib/eibnetmux.service` uses `--log_level=warning`. **Upgrade note:** versions before 2.0.12 read a level
  name as 0 and log nothing, so keep `--log_level=60` until the new binary is installed.
- New tests: `test/options_check.sh`, `test/security_check.sh` (with `sec_check.py`, `tcp_check.py`,
  `sec_live.py` and `sec_extra.py`; prints `RESULT: PASS` or `FAIL`), `test/address_check.sh`, `test/sighup_check.sh`.

## 2.0.11
- Strict KNXnet/IP handling is now the only behaviour. The option `-X` / `--strict_eibnet`, the
  `strict_eibnet` configuration field and the 2.0.3 code paths are removed (item 7):
  - one unacknowledged frame per connection, sent in queue order;
  - a repeated tunnelling request (same sequence number, because the ACK was lost) is acknowledged again but
    not forwarded a second time;
  - out-of-sequence or wrong-channel tunnelling requests are discarded without acknowledgement.
- **Upgrade note:** `-X` is now an unknown option. eibnetmux prints the usage and exits with status 255, so remove
  `-X` from your systemd unit or init script before upgrading.

## 2.0.10
- Forwarder wake-ups (item 14): the EIBnet/IP server, socket server and EIBD forwarders shared one condition
  variable, and a notification sent while a forwarder was busy was lost. The frame then waited for the next timed
  wake-up (up to 5 s; often at debug log level). Every forwarder now has its own condition plus a sticky pending
  flag that is checked under the mutex before waiting (`queueNotify()` / `queueWait()`).
- Transport connections (item 14):
  - a T_Connect to a device that another client holds a transport connection to is rejected at once with a
    T_Disconnect from the device to the tunnel address (plus the positive L_DATA_CON), instead of taking the
    device over;
  - an owner is released after 6 s without traffic (the KNX transport layer connection timeout; was 15 s);
  - the owner table grows as needed (was 32 entries);
  - rejected and dropped connection-oriented frames are logged as warnings (`Transport connection: ...`), at most
    10 per 60 s plus a summary line.
- New test `test/fwd_latency.py`; `test/tc_owner_check.py` and `test/owner_check.py` extended.

## 2.0.9
- Transport connection ownership in the EIBnet/IP and socket servers (item 13). All local clients share the
  tunnel's individual address. A client's T_Connect to device D makes it the owner of D:
  - connection-oriented frames (T_Connect, T_Disconnect, T_Data_Connected, T_ACK, T_NAK) from D to the tunnel
    address go only to the owner;
  - connection-oriented frames from a client are no longer copied to the other clients;
  - frames to an owned device from another client, and to the tunnel address itself, are not forwarded (the
    sender still gets its L_DATA_CON);
  - the owner is forgotten on T_Disconnect, when its connection closes, or after a timeout without traffic.
- Fixes ETS downloads that failed with "device could not be found" or "authentication failed" because another
  client (openHAB/Calimero) answered ETS's session frames with T_Disconnect. Group, broadcast and
  connectionless individual frames are unchanged.
- New test `test/tc_owner_check.py`.

## 2.0.8
- Channel owner check in the EIBnet/IP server (item 12): frames for an existing channel are only accepted from
  the client that owns it (UDP source = one of its control/data endpoints or the source of its CONNECT_REQUEST;
  in NAT mode the routed-back source).
  - CONNECTIONSTATE_REQUEST from anyone else: E_CONNECTION_ID (0x21);
  - DISCONNECT_REQUEST from anyone else: E_CONNECTION_ID, the channel stays open;
  - TUNNELLING and device management frames from anyone else: discarded (debug log line).
- Fixes a client that kept heartbeating a channel id from before an eibnetmux restart being answered E_NO_ERROR
  on another client's channel, so it never reconnected.
- New test `test/owner_check.py`.

## 2.0.7
- cEMI device management for DEVICE_MGMT connections, KNX 03.06.03 / 03.08.03 (item 11):
  - M_PropRead.req is answered with an M_PropRead.con that echoes IOT/OI/PID/NoE/SIX plus the value, or a
    negative con (NoE 0 + cEMI error code); M_PropWrite.req gets an M_PropWrite.con; M_Reset.req is ignored;
  - the con uses the connection's own outbound sequence counter, is sent without blocking the receiver thread,
    and is repeated once after 10 s without an ack; repeated requests are acked again but not processed.
- Fixes ETS connection tests that took about 13 s (the old code sent one hardcoded con with an uninitialised
  sequence counter and waited for its ack inside the receiver thread).
- Device management connections no longer get bus TUNNELLING_REQUESTs (they shared and advanced the
  connection's outbound sequence counter).
- New test `test/mgmt_probe.py`.

## 2.0.6
- NAT mode: a CONNECT_RESPONSE to a request with route-back HPAIs (0.0.0.0 and/or port 0) carries the route-back
  data endpoint 0.0.0.0:0, as KNX IP interfaces do (item 9). ETS 6 with "NAT" ticked stalled when it got the real
  address.

## 2.0.5
- KNXnet/IP NAT mode ("route back") in the EIBnet/IP server (item 9): an HPAI with IP 0.0.0.0 and/or port 0 in
  SEARCH, DESCRIPTION, CONNECT, CONNECTIONSTATE and DISCONNECT requests is replaced by the sender's address and
  port. ETS with "NAT" ticked and Calimero/openHAB with `useNAT=true` can connect.

## 2.0.4
First release of this fork: builds and runs on current Debian-based systems without external libraries.
- GNU Pth replaced by POSIX threads through a compatibility layer (`eibnetmux/pthcompat.c`) that keeps Pth's
  cooperative semantics (item 1); the C client library uses a header-only variant (item 3).
- zLogger replaced by a built-in logger with the same destinations, level masks and ring buffer (item 4).
- PolarSSL dropped; client authentication stays disabled, as in every build without PolarSSL (item 5).
- Autotools updated for autoconf 2.71+ / automake 1.16+, `-Werror` dropped, aarch64 recognised (item 8).
- Bug fixes (item 6): unaligned writes into packed structs, a crash without `/etc/protocols`, the TCP and Unix
  socket servers both starting the bus forwarder, a double close of client slots, channel ids from the network
  range-checked.
- New optional `-X` / `--strict_eibnet` (item 7; default off = 2.0.3 behaviour; made permanent in 2.0.11): on the
  EIBnet/IP server and on the tunnel to the KNX interface, at most one unacknowledged frame per connection, in
  queue order, so an acknowledgement that arrives while the queue is walked can no longer let a newer frame
  overtake an older one; repeated requests acknowledged but not forwarded twice; out-of-sequence requests
  discarded without acknowledgement.
- New `--log_dest=stderr` for systemd.
- Thread names truncated to the kernel limit of 15 characters.
