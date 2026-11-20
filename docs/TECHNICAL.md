# Technical notes: changes since eibnetmux 2.0.3

Item numbers are referenced in CHANGES.md.

## Changes
1. **GNU Pth is replaced by POSIX threads.** It is not a bundled copy of Pth. The new file `eibnetmux/pthcompat.c`
   implements the small part of the Pth API that eibnetmux uses on top of pthreads, so the daemon code is almost
   unchanged:
   * A single FIFO-fair "run token" makes sure only one eibnetmux thread runs daemon code at any time. A thread
     gives up the token only where Pth would switch threads: blocking I/O, `pth_yield`, `pth_nap`, condition and
     mutex waits, and `sigwait`. The code was written for Pth's cooperative model, so all of its shared state stays
     consistent without adding per-structure locks. That shared state is the request queues, the client
     connection tables, the statistics, the memory list and the logger.
   * I/O first tries without blocking while holding the token. Only if the call would block does the thread
     wait in `poll()` without the token, with the Pth timeout events turned into poll timeouts.
   * Mutexes are recursive and owned by a thread, as in Pth. Condition waits never wake spuriously, and a
     notify without broadcast wakes exactly one waiter.
   * `pth_abort` sets a flag and wakes the target thread with a private real-time signal through `ppoll()`, or
     with a condition broadcast. The target thread then exits through `pthread_exit()`. `pthread_cancel` is not
     used.
   * Signals: SIGINT, SIGTERM, SIGHUP (since 2.0.12), SIGUSR1 and SIGUSR2 are blocked in every thread. The
     main thread is the dedicated signal thread and receives them with `sigwait()`.
2. **`terminateConnection()` / `eibdTerminateConnection()`** are declared `noreturn`. An out-of-range id no
   longer falls through to code that uses it. Both end through `pth_exit` → `pthread_exit()`.
3. **The client library** (`libeibnetmux`, used by eibread/eibcommand/eibtrace and any C client) uses a header-only
   compat layer: plain blocking socket calls with `poll()` timeouts. Its API and ABI do not change, and
   `libeibnetmux.pc` no longer lists `-lpth`.
4. **zLogger is replaced** by the built-in `eibnetmux/log.c`, which is protected by a mutex. It keeps the same
   `--log_dest=file:|syslog:|udp:` destinations, level masks, ring buffer (`SIGUSR2` dumps it) and line format.
5. **PolarSSL is dropped.** It was only used for the optional client authentication of the TCP/Unix socket
   protocol (`[users]`, `[authorisations]`, `[dhm]`). In 2.0.3 that feature was built in whenever PolarSSL was
   found; without PolarSSL it was left out. This fork is always built without it: the socket protocol is
   unchanged apart from that, and the login commands `K`, `D` and `A` are answered with `E 0x04` (unknown
   command). `doc/eibnetmux_protocol.odt` (2.0.3) still describes them; it was not updated. The helper programs'
   sources (`hasher.c`, `dhm_genprime.c`), their man pages and `polarssl.m4` were deleted in 2.0.13.
6. Bug fixes found along the way:
   * Unaligned writes into packed structs in `eibnetip.c` (GCC 9+ error; unsafe on ARM).
   * A crash when `/etc/protocols` is missing (`getprotobyname()` returns NULL): the code now falls back to
     `IPPROTO_TCP`/`IPPROTO_UDP`.
   * The TCP and Unix socket servers could both start the bus forwarder, which duplicated frames to clients.
   * After a failed write, a client slot could be closed twice, or fd 0 could be closed.
   * Channel ids received from the network are range-checked. A KNXnet/IP packet with a channel id above 31 used
     to index past the connection table.
7. **Strict KNXnet/IP handling (always on since 2.0.11) and a new log switch.** 2.0.4 to 2.0.10 had the strict
   handling as the option `-X` / `--strict_eibnet` (default off = 2.0.3 behaviour). 2.0.11 removed the option and
   the 2.0.3 code paths: the strict handling is the only behaviour, and `-X` is now an unknown option (eibnetmux
   prints the usage and exits with status 255), so it must not be in the systemd unit any more.
   * Strict KNXnet/IP handling on both EIBnet/IP paths: the server towards ETS/openHAB and the tunnel to the KNX
     interface.
     - Each connection gets at most one unacknowledged frame, sent strictly in queue order, and the queue is
       re-walked as soon as an acknowledgement arrives. In 2.0.3, an acknowledgement that arrives while the
       queue is being walked can let a newer frame overtake an older one. The older frame is then lost (the
       acknowledgement clears the wrong queue entry) or sent about 5 s late. ETS point-to-point sessions
       suffer most, because T_ACKs and responses get lost and ETS has to repeat requests after its 3 s timeout.
     - A repeated frame (same sequence number as the previous one, because our ACK was lost) is acknowledged
       again but not forwarded a second time. 2.0.3 forwards it twice.
     - An out-of-sequence frame is discarded without an acknowledgement, as the KNXnet/IP spec requires.
       2.0.3 sends two TUNNELLING_ACKs with status E_SEQUENCE_NUMBER.
     ETS programming through eibnetmux depends on this (see the test results below and in the report).
   * `--log_dest=stderr` writes the log to stderr, so under systemd it goes to the journal. The default is
     still `file:/var/log/eibnetmux.log`.
8. Autotools now work with autoconf 2.71/2.72 and automake 1.16/1.17. `-Werror` is gone and `-Wall` stays.
   configure no longer looks for pth, zlogger or polarssl.
9. **KNXnet/IP NAT mode ("route back", new in 2.0.5).** An HPAI with IP 0.0.0.0 and/or port 0 in a SEARCH,
   DESCRIPTION, CONNECT, CONNECTIONSTATE or DISCONNECT request is replaced, right after `recvfrom()` in
   `server.c` (`routeBack()`), by the source address/port of the received datagram, as the KNXnet/IP spec
   requires. Responses, the connection table (each NAT client gets its own slot), the tunnel data endpoint and
   our own reply HPAI (real source IP towards the client) then use the real endpoint. ETS with "NAT" ticked and
   Calimero/openHAB with `useNAT=true` now connect; 2.0.4 and older sent their replies to 0.0.0.0:0. Requests with
   real HPAIs are not changed. The data endpoint of a NAT client is the source of its CONNECT_REQUEST, so the
   client must send tunnel data from the same socket (ETS, Calimero and knxd all do).
   **2.0.6:** the CONNECT_RESPONSE to a NAT-mode request (control or data HPAI was 0.0.0.0 / port 0) carries the
   route-back data endpoint `08 01 00 00 00 00 00 00` (0.0.0.0:0), exactly as the real KNX IP interface does,
   instead of eibnetmux's own address and port. ETS 6 with NAT ticked accepted 2.0.5's real address but then
   never sent a CONNECTIONSTATE_REQUEST and failed the test. `routeBack()` sets the global `eibnetNATRequest` for
   each datagram (reset to 0 every time); `handleConnectRequest()` zeroes the response's data endpoint only when it
   is set and logs `NAT mode: answering with route-back data endpoint` (debug). The connection table keeps the real
   addresses. Requests with real HPAIs get byte-for-byte the same response as in 2.0.5.
10. The `CONNECTIONSTATE_REQUEST` heartbeat in `client.c:183` already uses
   `sizeof( EIBNETIP_CONNECTSTATE_REQUEST )` in the original 2.0.3 source, so no change was needed there.
11. **cEMI device management (new in 2.0.7)** for device management connections (CRI `02 03`, KNX 03.06.03 cEMI
    and 03.08.03). Until 2.0.6, `cEMI_Mgmt_Server()` answered every DEVICE_CONFIGURATION_REQUEST with one
    hardcoded M_PropRead.con from an ETS3/N148 trace (`fb 00 0b 01 01 00 45 00`) with an uninitialised
    sequence counter (for example 0x80), and it waited for the client's ack *inside the receiver thread*, which
    could therefore not receive that ack: the server stalled 3 x 5 s (also for openHAB's tunnel) and resent.
    ETS's connection test took about 13 s. 2.0.7 (`eibnetip.c`):
    * The request is checked against the connection's receive sequence counter: expected → ack and process;
      previous one (our ack was lost) → ack again, not processed; anything else → discarded without ack.
    * M_PropRead.req (`fc`, IOT, OI, PID, NoE/SIX) → M_PropRead.con echoing IOT/OI/PID/NoE/SIX plus the value.
      SIX 0 returns the number of elements (NoE 1, `00 01`). Unknown object/instance/property → NoE 0 + error
      `07` (void DP); SIX/NoE beyond the one element → NoE 0 + `09` (property index range error).
    * M_PropWrite.req (`f6`) → M_PropWrite.con: positive (NoE echoed, no data) only for writing the current
      value 00 to the cEMI server object's PID_COMM_MODE; otherwise NoE 0 + `05` (read only), `07` (void DP),
      `09` (index range) or `01` (value out of range). Nothing is ever changed.
    * M_Reset.req (`f1`) is acknowledged and ignored; nothing is reset. Other message codes are ignored.
    * The .con goes out in a DEVICE_CONFIGURATION_REQUEST with the connection's own outbound sequence counter
      (starting at 0), without blocking the receiver thread. The counter advances on the matching
      DEVICE_CONFIGURATION_ACK; other acks are ignored (they no longer clear the connection). Without an ack
      the .con is repeated once after 10 s and dropped 10 s later (timer thread `EIBnetMgmtTimer`, only
      running while something is pending).
    * `server.c`: device management connections no longer get bus TUNNELLING_REQUESTs. They used to receive all
      bus traffic, and acknowledging it advanced the same outbound sequence counter, so a .con after bus
      traffic carried an unexpected sequence number. Tunnelling connections are unchanged.

    Supported properties (object instance 1 only; each has one element):
    | object (IOT) | PID | value |
    |---|---|---|
    | device object (0) | 1 PID_OBJECT_TYPE | `00 00` |
    | device object (0) | 11 PID_SERIAL_NUMBER | `00 01 11 11 11 11` (same as in DESCRIPTION_RESPONSE) |
    | device object (0) | 56 PID_MAX_APDULENGTH | `00 0F` (15) |
    | cEMI server object (8) | 1 PID_OBJECT_TYPE | `00 08` |
    | cEMI server object (8) | 51 PID_MEDIUM_TYPE | `00 02` (TP1) |
    | cEMI server object (8) | 52 PID_COMM_MODE | `00` (data link layer; writing 00 is accepted) |
    | cEMI server object (8) | 53 PID_MEDIUM_AVAILABILITY | `00 02` (TP1) |
    | cEMI server object (8) | 64 PID_COMM_MODES_SUPPORTED | `00 01` (data link layer) |
    | KNXnet/IP parameter object (11) | 1 PID_OBJECT_TYPE | `00 0B` |
    | KNXnet/IP parameter object (11) | 52 PID_KNX_INDIVIDUAL_ADDRESS | the tunnel address eibnetmux got from the interface |
    Everything else (for example device object PID 12 manufacturer ID) gets the negative con `07`.
12. **Channel owner check (new in 2.0.8).** Until 2.0.7 the EIBnet/IP server looked up CONNECTIONSTATE,
    DISCONNECT, TUNNELLING and DEVICE_CONFIGURATION frames by channel id alone. After an eibnetmux restart ETS
    (NAT mode) got channel 1, while openHAB (which had held channel 1 before the restart) kept heartbeating
    channel 1 and was answered E_NO_ERROR, so it never noticed that its tunnel was gone and received no KNX
    traffic (a debug capture showed its `ConnectionstateRequest` answered OK while ETS owned channel 1). 2.0.8 (`server.c`, `eibnetip.c`, `common.c`, `eibnetip_private.h`):
    * `routeBack()` also stores the UDP source of every datagram (`eibnetSrcIp`/`eibnetSrcPort`).
      `handleConnectRequest()` stores the client's control endpoint (`hpaiControl`, after route-back) and the
      source of the CONNECT_REQUEST (`connectSrcIp`/`connectSrcPort`) in the connection table, next to the data
      endpoint (`hpai`). `eibNetClearConnection()` clears them.
    * `fromChannelOwner()`: a frame for an existing channel is accepted only when its UDP source address is the
      owner's control or data endpoint address or the source address of its CONNECT_REQUEST, and its source
      port is the owner's control or data endpoint port or the CONNECT_REQUEST's source port. In NAT mode the
      stored endpoints are the routed-back source addresses. (Checking against the set of the owner's own
      endpoints instead of exactly the control endpoint for heartbeats and the data endpoint for tunnelling keeps
      clients working that use one socket for both, or whose HPAI address differs from the address they send
      from, e.g. a client bound to the LAN address that talks to 127.0.0.1.)
    * CONNECTIONSTATE_REQUEST from anyone else: CONNECTIONSTATE_RESPONSE `E_CONNECTION_ID` (0x21), the
      channel's heartbeat timer is not refreshed. DISCONNECT_REQUEST from anyone else: DISCONNECT_RESPONSE
      `E_CONNECTION_ID`, the channel stays open. TUNNELLING_REQUEST/ACK and DEVICE_CONFIGURATION_REQUEST/ACK
      from anyone else: discarded without acknowledgement. Each logs a debug line
      `<frame> for channel N from IP:port rejected - channel belongs to IP:port`.
    * Frames from the owner and frames for unknown channels are handled exactly as in 2.0.7 (unknown channel:
      0x21 as before). A stale client now gets 0x21 on its next heartbeat and reconnects by itself.
13. **Transport connection ownership (new in 2.0.9).** All local clients share one individual address on the bus,
    the address of eibnetmux's tunnel to the interface (whatever the interface assigns). Until
    2.0.8 ETS's point-to-point session (T_Connect, T_Data_Connected, T_ACK/T_NAK, T_Disconnect; KNX 03.03.04) was
    copied as L_DATA_IND to openHAB, and the device's replies to the tunnel address went to every client. Calimero
    (openHAB) treated them as unexpected and answered with T_Disconnect, to the tunnel address and to the device,
    so the device dropped ETS's connection. In a debug capture, ETS's T_Connect to a device (1.1.10 here) was copied
    to openHAB, openHAB sent T_Disconnect to the tunnel address several times and twice to 1.1.10 after the device's
    T_ACK; ETS reported "device 1.1.10 could not be found". Intermittent "Authentication failed" downloads were the
    same mechanism. 2.0.9 (`common.c` tcOutgoing/tcIncoming/tcForgetOwner, `queue.c`
    queueAddRequestOwner, `eibnetip.c`, `socketserver.c`):
    * Connection-oriented = individually addressed L_Data with TPCI bit 7 (control: T_Connect `0x80`, T_Disconnect
      `0x81`, T_ACK `0xC2|seq<<2`, T_NAK `0xC3|seq<<2`, mask `0xC3`) or TPCI bits 7..6 = `01` (T_Data_Connected).
      Group, broadcast and connectionless individual frames (TPCI `00xxxxxx`) are not touched, nor are frames with
      cEMI additional info.
    * A client's T_Connect to a free device D makes it the owner of D (connection id). Since 2.0.10 a T_Connect
      from another client while D has an owner is rejected (item 14); until 2.0.9 it took D over. Owners are
      forgotten on T_Disconnect from the owner or from D, when the owner's connection closes
      (`eibNetClearConnection`, `socketClearConnection`), or after `TC_OWNER_TIMEOUT` without traffic: 6 s since
      2.0.10 (the KNX transport layer connection timeout), 15 s in 2.0.9. The table grows as needed since 2.0.10
      (2.0.9: 32 devices).
    * From a client: connection-oriented frames are forwarded to the bus and confirmed (L_DATA_CON) as before, but
      no longer copied as L_DATA_IND to the other local clients. Frames to D from a client that is not D's owner
      while D has one, and frames to the tunnel address itself, are not forwarded; the sender still gets a positive
      L_DATA_CON. Debug lines: `Connection N: T_Connect to D - transport connection owner`, `... dropped -
      transport connection belongs to connection N`, `... to the tunnel address ... dropped`.
    * From the bus: connection-oriented frames from D to the tunnel address are queued only for D's owner
      (EIBnet/IP: only the owner's channel is marked pending; socket server passthrough connections: `tc_owner`).
      Without an owner they go to all clients as before. Debug: `T_ACK from D only to connection N`.
    * The EIBD server only implements group/broadcast/monitor connections (no T_ connections), so it needs no
      change; bus monitors (socket and EIBD) still see everything. Device management connections are not involved.
14. **Forwarder wake-ups and transport connection refinements (new in 2.0.10).**
    * Forwarders (`queue.c` `queueNotify()`/`queueWait()`): the EIBnet/IP server, socket server and EIBD
      forwarders all waited on one condition (`condQueueServer`), the client forwarder on `condQueueClient`. A
      notification only reached a thread that was waiting at that moment, and one forwarder could consume the
      wake-up of another. A frame queued while a forwarder was busy (queue walk, log line, mutex) then waited
      for the next timed wake-up: the 5 s resend timer, or up to 15 s. Now every forwarder has its own condition
      and a sticky pending flag, set by `queueNotify()` and checked and cleared by `queueWait()` under
      `mtxQueueWakeup` before it waits. The shared conditions and `mtxQueueServer` are gone.
    * Busy rejection: a T_Connect to a device owned by another client is not forwarded. The sender gets its
      positive L_DATA_CON and at once a T_Disconnect from the device to the tunnel address, which is what the
      device itself would answer (`TC_REJECT`, `tcRejectFrame()`, `queueAddRequestLocal()`). This frame never
      was on the bus, so socket bus monitors don't get it. Other connection-oriented frames from non-owners are
      still dropped with a positive L_DATA_CON, as in 2.0.9.
    * The owner is released after 6 s without traffic in either direction (`CLOCK_MONOTONIC`, ms).
    * The owner table grows as needed (16, 32, 64, ... entries); it never holds more than one entry per device.
    * Rejected and dropped connection-oriented frames are logged as warnings (level value 4, included in the
      recommended `--log_level=warning`, which is 60): `Transport connection: connection N: T_Connect to D rejected with T_Disconnect - device busy with
      connection M`, `... dropped - transport connection belongs to connection M`, `... to the tunnel address ...
      dropped`. At most 10 per 60 s; the next warning after that window is preceded by `N further
      rejected/dropped frames not logged in the last 60 s`.
15. **Command line and security file (new in 2.0.12).**
    * Named log levels (`config.c` `configParseLogLevel()`): `--log_level` and `--ring_level` accept a number
      (decimal, the bitmask as before; trailing characters, negative values and values above `UINT_MAX` are
      rejected) or names, case-insensitive, separated by `,` and ORed together. Ladder names add a level and
      everything more severe: `fatal` 32, `critical` 48, `error` 56, `warning` 60, `info` 61, `verbose` 63,
      `debug` 191, `trace` 4031 (debug plus the four trace categories). Single categories: `trace-client` 256,
      `trace-server` 512, `trace-socket` 1024, `trace-eibd` 2048; `none` is 0. Bits 64 (user) and 4096 (memory)
      have no name; no message uses them (`logMemory` is empty). An empty element or unknown name prints
      `Invalid log level '...' for -l/--log_level` (or `-r/--ring_level`), the usage, and exits with status 255.
      Filtering is unchanged (`logLevel & level`).
    * `-h` / `--help` prints the usage to stdout and exits 0 (before, it was an unknown option: usage on stderr,
      status 255). The usage text no longer lists the never implemented `-T`, gives the eibd server as TCP 6720
      (it said `port=$$$`), and lists `-c` / `--maxsocketclients` (default 20), `-Q`, `-V` and the
      `[ip][:port]` syntax. Short options take their optional argument without `=` (`-s:3672`); `-s=...` is read
      as an address and rejected.
    * `-A` / `--address`: the `inet_aton()` result was tested the wrong way round, so a valid address was
      rejected; and on Linux `network_getsourceaddress()` (rtnetlink) ignored `config.ip` anyway. Now an invalid
      address is an error, and a valid one is used as the source address in all KNXnet/IP HPAIs (CONNECT_REQUEST
      to the interface and CONNECT_RESPONSE to clients).
    * Security file parser (`configSecurityRead()`): the log messages for an invalid type, address and mask had
      their arguments swapped (`%d` for the text and `%s` for the line number), and a rule without a mask passed
      NULL to `inet_pton()`. Each of these crashed eibnetmux (SIGSEGV), also for a CIDR mask such as `/24` and for
      `maxauth: allow`. Now a rule without a mask matches the single address; an invalid line is logged and makes
      the whole file invalid (start-up fails, a reload keeps the current rules; before, some errors
      returned without closing the file); `maxauth` also accepts `allow` (as well as `all`); lines in
      `[users]`, `[authorisations]` and `[dhm]` get `Section [...] is not supported (client authentication was
      removed in 2.0.4) - line N ignored`.
    * Default deny: up to 2.0.11 an address that matched no rule in `[eibnetip]` could connect and received
      the bus traffic; only its tunnelling requests were refused with E_NOT_AUTHORIZED (`defaultAuthEIBnet`
      was deny once the section had a rule, but only the frame checks used it). In `[eibd]` it was accepted
      with deny rights, and in `[clients]` it was accepted (`defaultAuthClient` was never checked). Now all
      servers use `securityCheck(rules, ip, &rule)` (`config.c`): no rules - allow; first matching rule - its
      type; rules but no match - deny. KNXnet/IP drops a denied datagram before it is parsed (no
      CONNECT_RESPONSE, so no channel and no bus traffic) and logs `Blocked request from ip:port (no matching
      rule)` or `(rule N)`; eibd and TCP close the connection after `accept()`.
    * The Unix socket server checks `[clients]` with 127.0.0.1 as the peer address (a Unix peer has no IP;
      127.0.0.1 is what a local TCP client would have). The file permissions of the socket still apply.
    * Signals: up to 2.0.11 `SIGUSR1` reloaded the security file and nothing else; `SIGHUP` was not handled
      and terminated eibnetmux (status 129). There is no log reopen. Now `SIGHUP` is in the blocked set and the
      `sigwait()` set (and in `pthcompat.c`'s managed signals; without that the pthreads build still terminated on it)
      and does the same as `SIGUSR1`. Without `-S` a reload is logged and ignored (before, `fopen(NULL)`).
    * Reload: `configReadSecurity()` now starts from `maxauth` = allow instead of the current value, so the
      file is the only source (a removed `maxauth` line, or a level set with the management command, is reset).
      After the new set is installed, `EIBnetServerSecurityReload()` checks every tunnelling connection's
      source address and sends a DISCONNECT_REQUEST to the control endpoint of each denied one, then frees the
      channel; `EIBDSecurityReload()` and `SocketSecurityReload()` call `shutdown()` on each denied socket
      (`getpeername()`; Unix = 127.0.0.1), and the connection's own thread cleans up. KNXnet/IP rights are
      checked per frame and follow the new rules at once.
    * `admin` (new `eSecAddrType` value, `[clients]` only; in `[eibnetip]`/`[eibd]` it is an invalid type): the
      management commands of the socket protocol (`SOCKET_CMD_MGMT_CLIENT`, `_GETLOG`, `_SETLOG`, `_GETBLOCK`,
      `_SETBLOCK`, `_CLOSE`, `_STATUS`) go through `checkAuthorisation()` with the `authMgmt*` bits. Up to 2.0.11
      that function allowed everything when built without authentication. Now, when `[clients]` has rules, these
      bits need `securityCheck()` to return `admin` for the peer address, read with `getpeername()` at each command
      (`socketPeerIp()`; Unix = 127.0.0.1), so a reload applies to open connections at the next command. A refusal
      logs `Connection N from ip: management command refused (needs 'admin' in [clients])` and returns
      `SOCKET_STAT_ERROR` / `E_UNAUTHORISED` (0x06) as the existing code path did; the C library maps that to
      `ENMX_E_UNAUTHORISED` (-12) and the connection stays usable. Without `-S` or with an empty `[clients]`
      the commands stay open (compatibility). Why a new type and not "allow = admin": hosts that only read and
      write group addresses (openHAB, scripts) should not be able to close other clients' connections, change the
      log level or the KNXnet/IP `maxauth`.
    * eibd rights on reload: `EIBD_INFO` keeps the connection's `authorisation` and rule number; the frame check
      reads it from there instead of a local variable, and `EIBDSecurityReload()` recomputes it (rule capped by
      `maxauth`) and logs `Connection N from ip: rights changed from write to read by the reloaded security rules`.
    * `maxauth: deny`: the KNXnet/IP and eibd servers cap the rule with `maxauth` before the accept/drop decision,
      so a capped `deny` refuses like a `deny` rule (`Blocked request from ip:port (maxauth deny)`); the reload
      functions use the same cap. The TCP/Unix server has no `maxauth`.
    * Device management (`handleConnectRequest()`, `DEVICE_MGMT_CONNECTION`): the capped type must be `allow`,
      otherwise the CONNECT_RESPONSE status is 0x22 E_CONNECTION_TYPE (logged as `Device management request from
      ip refused: needs 'allow', has 'write'`). 0x22 is a KNXnet/IP Core v1 code that every client handles (ETS:
      "not supported"); 0x28 E_AUTHORISATION_ERROR belongs to Core v2 / KNX Secure (extended CRI, credentials)
      and older clients may not know it; 0x05 E_NOT_AUTHORIZED is not a CONNECT_RESPONSE code in the spec.
      `handleDeviceManagement()` also discards frames of a connection without `allow`, and
      `EIBnetServerSecurityReload()` disconnects device management connections that lose `allow`.
    * Unix socket log lines name the socket instead of `127.0.0.1:0` (`Blocked request from the unix socket (as
      127.0.0.1, rule 2)`, `Connection request on the unix socket`).
16. **`-i` / `-g` validation and the client samples (new in 2.0.13).**
    * `ConfigLoad()` (`config.c`) looks a `-i` / `-g` value up with `getpwnam()` / `getgrnam()` first. If the
      name is not found and the value is not a plain decimal number (`strtoul()`, whole string, at most
      `INT_MAX`), it prints `Unknown user 'x' for -i/--user` (or `Unknown group 'x' for -g/--group`) to stderr and
      returns -1; `main()` then prints the usage and exits with status 255. This happens while the command line
      is parsed, before logging is set up, before `-d` and before any server socket is opened. Up to 2.0.12 an
      unknown name left the id at 0, so eibnetmux ran on as root without a message, and a value such as `12abc`
      was taken as 12. Numeric ids are still accepted without a passwd/group entry. Without `-i` / `-g` nothing
      changes: no `setuid()` / `setgid()` is done. `test/options_check.sh` checks names, numbers, unknown names
      and that start-up stops before the servers.
    * `client_samples/` holds the client samples (eibnetmuxclientsamples 1.7.1 by Urs Zurbuchen, with the
      build fixes of the unofficial 1.7.2). One non-recursive `Makefile.am` builds them against the in-tree
      `libeibnetmux.la` and a libtool convenience library from `mylib.c`. The sources include
      `<eibnetmux/enmx_lib.h>`; the Makefile copies the header to `$(builddir)/include/eibnetmux/` so that this
      works in VPATH builds and `make distcheck`. `pth_search.c` (GNU Pth only, never built) is not included.
    * Build: `--with-php-dir=DIR` (default `$(datadir)/php`) replaces the `grep php5` detection, `--enable-php`
      is honoured without PHP in PATH (with a warning), and the PHP file is installed as `phplib_DATA`, so
      `DESTDIR` works. `libeibnetmux.pc` uses `@libdir@` and `@includedir@`. The dead PolarSSL block,
      `--disable-authentication`, `@LIBPOLARSSL@`, `-O0` in the daemon's `AM_CFLAGS` and the `WITH_AUTHENTICATION`
      Makefile conditionals are gone.
    * `enmx_errormessage()` (`client_lib/c/geterror.c`): the message table lacked a comma after "System
      resource problem", so the compiler joined two strings and the table had 26 instead of 27 entries; codes
      -19 to -25 returned the next code's text and -26 read past the end. The comma is added and the range
      check uses the table size.
    * `_enmx_send()` (`internal.c`) and the exit command in `enmx_close()` (`connection.c`) use `send()` with
      `MSG_NOSIGNAL` (`ENMX_SEND_FLAGS` in `enmx_lib.private.h`, 0 where the flag does not exist) instead of
      `write()`. A client denied by `[clients]` was killed by `SIGPIPE`; now `enmx_open()` returns
      `ENMX_E_REGISTER_CLIENT`. The `enmx_close()` loop also stops on errors other than `EAGAIN` (before, it
      retried forever, for example on `EPIPE` in a program that ignores `SIGPIPE`).

17. **Bug fixes (new in 2.0.14, from eibnetmux_light 1.0.0).**
    * `clientDisconnect()` (`client.c`) and `serverShutdown()` (`server.c`) passed
      `sizeof(EIBNETIP_HEADER) + sizeof(EIBNETIP_DISCONNECT_REQUEST)` to `eibNetIpSendControl()`, which adds the
      header itself, so the frame was 22 bytes with a total length of 22 in the header. KNX IP interfaces drop a
      DISCONNECT_REQUEST that is not 16 bytes, so the tunnel stayed allocated until the interface's 120 s
      timeout. The length is now `sizeof(EIBNETIP_DISCONNECT_REQUEST)`.
    * `handleTunneling()` (`eibnetip.c`), server branch: `keep_buffer` was set to TRUE for every cEMI code, but
      only L_Data.req and L_Data.ind queue `rcvdata`. For other codes (for example M_PropRead.req on a tunnel
      channel) the caller (`server.c`) gave the buffer up and allocated a new one, so one buffer leaked per
      frame. Other codes now return `keep_buffer` FALSE and the buffer is reused.
    * `getConnectionId()` (`util.c`): after a roll-over it built a list of used ids with `eibGetUsedIds()`,
      `socketGetUsedIds()` and `eibdGetUsedIds()`, which got `uint32_t **` but wrote through `*array[n]` and
      reallocated a local copy (and `eibdGetUsedIds()` had no NULL check). They are replaced by
      `eibIdInUse()`, `socketIdInUse()` and `eibdIdInUse()`; `getConnectionId()` increments (skipping 0) until
      an id is not in use. Before a roll-over the ids are the same as before (1, 2, 3, ...).

18. **Bug fixes (new in 2.0.15, from eibnetmux_light 1.0.1).**
    * `queueAddRequestOwner()` (`queue.c`): `pending_eibnet &= 0xfe` was meant to clear channel 0 but also
      cleared bits 8..31 of the 32-bit `connmask_t`, so KNXnet/IP server clients on channel 8 and above never got
      frames from the bus. Now `&= ~(connmask_t)1`; all channel mask shifts use `(connmask_t)1` /
      `(clientmask_t)1`.
    * `EIBnetIPProtocolHandler()` (`eibnetip.c`) discards packets shorter than the minimum for their service
      type (`minimumLength()`); `handleTunneling()` requires a 4-byte connection header and, for L_Data
      frames, a length field that fits the frame (`validLData()`). Before, an 11-byte TUNNELLING_REQUEST made
      `eibNetModifyRequest()` write past its buffer. `handleConnectRequest()` requires 8-byte HPAIs and a CRI
      that fits (the length fields were used as offsets), refuses an unknown connection type with
      E_CONNECTION_TYPE and answers errors with channel id + status only. `handleDisconnectRequest()` answers
      an unknown channel with E_CONNECTION_ID.
    * `EIBNETIP_FRAME_SIZE` (receive buffer) 64 -> 512 bytes; longer frames were truncated and dropped.
    * `Shutdown()` sets exit status 1 (fatal errors); a KNXnet/IP server bind failure calls `Shutdown()` (before,
      only the server thread ended). A failing source address lookup in `clientConnect()` is a normal, retried
      connect failure instead of a fatal error.
    * `setupSignalling()` (`common.c`) allocates once; `releaseSignalling()` is gone (it leaked per reconnect and
      freed the condition at shutdown while a thread could wait on it).
    * The forwarders (`client.c`, `server.c`) send a DISCONNECT_REQUEST and log a warning when they give up after
      3 unacknowledged attempts (before: silent clear). `serverDisconnect()` is shared with `serverShutdown()`.
    * DIB device status 0 (was 1, programming mode). Netlink socket closed on errors, `RTM_PAYLOAD()` for the
      route attributes (`network.c`). Missing log arguments (`msgMemory`, `msgEIBnetSocket`, `msgInitThread`,
      `msgEIBDBadCommand`) and debug format types.

## openHAB KNX binding pointing to eibnetmux
openHAB on the same host (`things/knx.things`). Only the bridge changes; the KNX device things and items stay the same:
```
Bridge knx:ip:bridge "KNX via eibnetmux" [
    type="TUNNEL",
    ipAddress="127.0.0.1",          // or the address given to --eib_server
    portNumber=3671,
    localIp="127.0.0.1",            // address openHAB uses to reach eibnetmux (the host's LAN IP if --eib_server binds to it)
    useNAT=false,                   // NAT/route-back mode (HPAI 0.0.0.0) works since 2.0.5/2.0.6, but is not needed here
    readingPause=50,
    responseTimeout=10,
    readRetriesLimit=3,
    autoReconnectPeriod=60
] { }
```
If `--eib_server` binds to the LAN address, use that address for both `ipAddress` and `localIp`.

## ETS
Add a KNXnet/IP interface by hand (or use discovery: eibnetmux answers SEARCH and DESCRIPTION as
"eibnetmux" followed by the version, for example "eibnetmux 2.0.13"). Use the eibnetmux host's address and port 3671, tunnelling. NAT mode works since 2.0.6 (needed when ETS runs
in a VM with NAT networking); 2.0.5 accepted the connection but ETS stalled on its data endpoint, and 2.0.4
and older only work with NAT unticked. ETS then programs bus devices
through the tunnel: T_Connect, T_Data_Connected with T_ACK, memory and property services, T_Disconnect.
eibnetmux passes these frames through unchanged.

Limits of eibnetmux's EIBnet/IP server. These are inherited from 2.0.3:
* At most 31 KNXnet/IP client connections. They all share the individual address of eibnetmux's single
  tunnel. Since 2.0.9 a client's point-to-point (transport connection) session is kept away from the other
  clients (item 13). A device holds one transport connection at a time, and eibnetmux enforces that across its
  clients: while client A holds a session to D, client B's T_Connect to D gets an immediate T_Disconnect from D
  (since 2.0.10; 2.0.9 let it take over), and B's other connection-oriented frames to D are discarded. That is
  the correct KNX behaviour, not a limit. A crashed owner frees D after 6 s, or at once when its connection closes.
* Only link-layer tunnelling is supported. A bus monitor connection is only possible when eibnetmux is built
  with `./configure --enable-busmonitor` and no other client is connected. Raw tunnelling, remote logging/configuration and
  routing (multicast) are not supported, and neither are KNXnet/IP Secure or Tunnelling v2 (TCP).
* A *device management connection* to the interface itself answers the read-only properties listed in item 11
  (since 2.0.7). ETS cannot change eibnetmux's own properties, such as the tunnel address. This does not affect
  programming of bus devices.
* Every client gets the same individual address in its CONNECT_RESPONSE: the address of eibnetmux's
  own tunnel to the interface (for example 1.1.250), as in 2.0.3. A pool of separate addresses is not possible with a
  single upstream tunnel. The KNX IP interface only passes point-to-point frames addressed to that tunnel's
  address back to eibnetmux, so device responses to any other address would never come back.
* L_Data.con for frames from KNXnet/IP clients is generated by eibnetmux right away (always positive). The
  confirmation from the real interface is not passed on.
* An ETS session and openHAB share the tunnel address. Keep openHAB from doing its own device management,
  such as KNX device things with `fetch=true`, while ETS programs, or pause the openHAB KNX bridge during
  larger ETS downloads.
* By default `--eib_server` listens on all interfaces, and anyone who can reach UDP 3671 can program KNX
  devices. Bind it to a specific address, and use `--security=file` if needed.

## Test harness (loopback only; it never touches a KNX installation)
* `test/fake_knx_gateway.py` is a fake KNXnet/IP tunnelling server that listens only on loopback.
* For a ThreadSanitizer build, configure with `CFLAGS="-O1 -g -fsanitize=thread" LDFLAGS=-fsanitize=thread`.
* `test/run_tc.sh <eibnetmux> <loglevel>` runs `tc_owner_check.py`, `owner_check.py`, `mgmt_probe.py` (with and
  without NAT) and `proto_check.py` against eibnetmux and the fake gateway; `test/run_lat.sh <eibnetmux> <loglevel>
  <n>` runs `fwd_latency.py`; `test/ratelimit_check.py <port>` triggers more than 10 rejections to check the
  warning rate limit.
* `test/run_test.sh <eibnetmux> <eibread> <eibcommand>` (the client samples, built in `client_samples/`
  since 2.0.13) runs these checks: read, write, a second client, the 60 s heartbeat (`HEARTBEAT_WAIT=65`),
  the `SIGUSR2` dump and a clean `SIGINT` shutdown.
* `test/eibserver_test.sh <eibnetmux> [seconds] [--ghost] [--nat] [--idle]` tests the EIBnet/IP server path with
  `test/knx_tunnel_clients.py`. An ETS-like KNXnet/IP client runs point-to-point sessions against a
  simulated device 1.1.10 in the fake gateway: T_Connect, DeviceDescriptor_Read, Memory_Write and read-back,
  PropertyValue_Write/Read, T_ACKs and T_Disconnect. At the same time an openHAB-like client sends group
  writes and reads. The test checks sequence numbers, T_ACK latency (must be under 3 s), L_Data.con, that each
  client receives the other's telegrams, and clean DISCONNECTs. `--ghost` adds a third client that vanishes
  without DISCONNECT, and `--nat` makes the clients use NAT mode (HPAI 0.0.0.0:0). Set `MUX_ARGS="..."` to pass options to eibnetmux and `HB=60` for the heartbeat
  interval. With `--idle`, a client that only sends heartbeats is added (use a run longer
  than 2 minutes).
* `test/fwd_latency.py <host> <port> <M/MI/S> [--n N] [--gap S] [--limit S]` (2.0.10): client A sends N
  GroupValue_Reads one after the other and measures A's L_Data.con, client B's forwarded L_Data.ind and the
  response from the bus. It fails if any frame is missing or slower than `--limit` (default 1 s).
* `test/tc_owner_check.py <host> <port> <device> [--ga M/MI/S] [--many LINE] [--count N]`: 2.0.9 ownership
  checks (a) plus, since 2.0.10, (c) busy rejection, (e) release after 6 s idle and (f) N (default 40)
  simultaneous transport connections to LINE.1..N (default 1.14, a line that should not exist).
  `test/owner_check.py ... --ga M/MI/S [--reads N]` also measures forwarder latency (section (e)).
* `test/proto_check.py <port>` checks how KNXnet/IP sequence counters are handled: a repeated frame, an
  out-of-sequence frame, and CONNECTIONSTATE afterwards.
* 2.0.12: `test/options_check.sh <eibnetmux>` checks the command line with `-Q` (log level names, numbers and
  errors, `-h`, `-V`, `-A`; since 2.0.13 also `-i` / `-g`); `test/security_check.sh <eibnetmux> [dir]` runs
  `sec_check.py` (KNXnet/IP clients from several loopback source addresses: CONNECT, group write, group read,
  T_Connect, which frames reach the fake gateway, who receives a group write) and `tcp_check.py` (TCP and Unix
  socket) against a security file, then `sec_live.py` keeps KNXnet/IP, TCP, eibd and Unix connections open
  across a `SIGHUP` reload, followed by a `SIGUSR1` reload to empty sections, back to rules, an invalid file,
  and a reload without `-S`; the output is compared with the expected lines (`RESULT: PASS` / `FAIL`, exit
  status 1 on failure).
  `test/address_check.sh <eibnetmux> [-A ip]` shows the address in the HPAIs; `test/sighup_check.sh
  <eibnetmux> [dir]` checks that `SIGHUP` reloads and eibnetmux keeps running.
* `test/stress_test.sh <bindir> [seconds] [workers]` (bindir with eibnetmux, eibread and eibcommand, for
  example the `bin` directory of an install) runs parallel eibread/eibcommand workers and two bus
  monitors. It also kills monitor clients with `kill -9` to exercise the disconnect paths. It reports failures,
  the thread count, sanitizer output and whether shutdown was clean.
* 2.0.14: `test/shutdown_check.sh <eibnetmux>` stops eibnetmux with `SIGTERM` while a KNXnet/IP client is
  connected; the gateway and the client must each get a 16-byte DISCONNECT_REQUEST (`fake_knx_gateway.py`
  ignores other lengths). `test/leak_check.sh <eibnetmux> [count]` runs `leak_probe.py`: count (default 10000)
  M_PropRead.req on a tunnel channel, then on a device management connection; VmRSS growth after the first
  1000 frames must stay under 64 kB. Both accept `MUX_PREFIX` / `MUX_ARGS`.

