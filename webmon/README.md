# webmon (unmaintained)

webmon is the web status page for eibnetmux from the original 2.0.3 release (Urs Zurbuchen, 2009). It is kept
for reference only: **it is unmaintained, not installed by `make install` and not tested** in this fork. No code in
it has been changed.

## Security warning

webmon uses eibnetmux's management commands over TCP: the status report, changing the log level and
**"Disconnect from bus"**, which disconnects eibnetmux's tunnel from the KNX interface for all clients
(ETS, openHAB, ...) until it is connected again.

- **Run eibnetmux with a security file (`-S`)** and give `admin` in `[clients]` only to the address the web
  server connects from (127.0.0.1 if it runs on the same host):

  ```
  [clients]
  admin: 127.0.0.1 / 255.255.255.255      # webmon on this host
  ```

  Without `-S`, or with an empty `[clients]` section, every client that reaches eibnetmux's TCP port (`-t`,
  4390) can use the management commands.
- **Protect the web page itself** (web server authentication, local network only). Anyone who can open the page
  can use its buttons, whatever the `[clients]` rules say, because eibnetmux only sees the web server's address.
- Without an `admin` rule for the web server, the management commands fail with "unauthorised" (eibnetmux
  2.0.12 and later).

## Use

There is no install rule. To try it:

1. `./configure` creates `webmon/index.php` from `index.php.in`.
2. Copy `index.php`, `mgmt_connect.php`, `config.php`, `eibnetmux.css` and the images into a directory served by a
   web server with PHP, together with `client_lib/php/eibnetmux.php` (or install that with
   `./configure --enable-php --with-php-dir=...` into a directory in PHP's `include_path`).
3. Set the eibnetmux host and port in `config.php` (default `localhost:4390`; eibnetmux needs `-t`).

## Known problems (not fixed)

- "Increase/Decrease log level" steps through single bits (0, 1, 3, 7, ...), the old bitmask model, not the
  level ladder of 2.0.12 (`warning` = 60 and so on).
- The fallback and menu link `status.php` in `mgmt_connect.php` does not exist (the page is `index.php`).
- The Unix socket is shown as "Named pipe". The "authentication" field is always 0.
- The footer links to the original project, <http://eibnetmux.sourceforge.net/>.
