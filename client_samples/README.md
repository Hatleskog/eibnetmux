# eibnetmux client samples

Command-line clients for eibnetmux's TCP protocol, written by Urs Zurbuchen as the separate package
*eibnetmuxclientsamples* (last upstream release 1.7.1 on <https://sourceforge.net/projects/eibnetmux/>). Since
eibnetmux 2.0.13 they are part of this source tree. They are an example of how to use the C client library
`libeibnetmux`, and some of them are useful tools.

## Building

They are built with the main tree (`./configure && make`, see `INSTALL`) against the in-tree `libeibnetmux`, and
`make install` installs them to `$(bindir)`. `./configure --disable-samples` leaves them out; with
`--enable-clientonly` they are not built either.

The sources include `<eibnetmux/enmx_lib.h>` (the installed form). For the in-tree build, the Makefile copies
`client_lib/c/enmx_lib.h` to `client_samples/include/eibnetmux/` in the build directory. To build one of them
against an installed libeibnetmux instead:

```bash
cc -o eibread eibread.c mylib.c $(pkg-config --cflags --libs libeibnetmux)
```

## Programs

Installed: `eibread`, `eibcommand`, `eibmultiread`, `eibtrace`, `eibstatus`, `readmemory`, `writememory`,
`resetdevice`. Built but not installed: `decode` (decodes a frame given on the command line), `firereads` and
`search` (lists eibnetmux servers found on the network).

```bash
eibread -s 127.0.0.1:4390 1/2/3             # read group address 1/2/3
eibcommand -s 127.0.0.1:4390 1/2/4 1 1      # write EIS type 1 (switch), value 1, to 1/2/4
eibtrace 127.0.0.1:4390                     # show bus traffic (-c count: stop after count frames)
eibstatus 127.0.0.1:4390                    # status report and connected clients
```

A program started with wrong arguments prints its usage. `eibtrace` and `eibstatus` take the server as an
argument; the others use `-s host:port`. Without a server, the programs search for an eibnetmux
server on the network first. The programs connect over TCP (eibnetmux `-t`), not the Unix socket.

Notes for this fork:
- `eibstatus` uses a management command. With a security file whose `[clients]` section has rules, the host
  needs an `admin` rule; otherwise it fails with "unauthorised".
- `readmemory`, `writememory` and `resetdevice` open point-to-point connections to a device, and the last two
  change it: use them only if you know what you are doing.
- The `-u user` option (login with a password) is not supported: client authentication was removed, so the login
  fails.

## PHP samples

`php/readgroup.php`, `php/writegroup.php` and `php/getstatus.php` use the legacy PHP library
`client_lib/php/eibnetmux.php`, which must be in PHP's `include_path` (see `INSTALL`). They are not tested.

## Licence

The C sources are GPL version 3 or later (see the notices in the files and `COPYING` at the top of the tree).
The PHP samples have no notice of their own; they come from the same upstream package. Changes for this fork
are listed in `Changelog`.
