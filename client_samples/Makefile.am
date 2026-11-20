#
# eibnetmux - eibnet/ip multiplexer
# client samples (formerly the separate package eibnetmuxclientsamples 1.7.x)
# Modified 2026 by Espen Hatleskog
#
# Built with the main tree against the in-tree libeibnetmux.
# The samples include <eibnetmux/enmx_lib.h>, the same form as programs that
# use an installed libeibnetmux. For the in-tree build the header is copied to
# $(builddir)/include/eibnetmux/ (works for out-of-tree builds and distcheck).
#

AUTOMAKE_OPTIONS = foreign

MAINTAINERCLEANFILES    = Makefile.in

AM_CFLAGS = -Wall -Wstrict-prototypes
AM_CPPFLAGS = -I$(builddir)/include -I$(srcdir)

BUILT_SOURCES = include/eibnetmux/enmx_lib.h
CLEANFILES = include/eibnetmux/enmx_lib.h

include/eibnetmux/enmx_lib.h: $(top_srcdir)/client_lib/c/enmx_lib.h
	@$(MKDIR_P) include/eibnetmux
	cp $(top_srcdir)/client_lib/c/enmx_lib.h $@

clean-local:
	-rmdir include/eibnetmux include 2>/dev/null || true

# helper functions shared by the samples (not installed)
noinst_LTLIBRARIES = libmy.la
libmy_la_SOURCES = mylib.c mylib.h

ENMX = $(top_builddir)/client_lib/c/libeibnetmux.la
LDADD = libmy.la $(ENMX)

# installed
bin_PROGRAMS = eibcommand eibmultiread eibread eibstatus eibtrace readmemory resetdevice writememory
# built, not installed
noinst_PROGRAMS = decode firereads search

eibcommand_SOURCES   = eibcommand.c
eibmultiread_SOURCES = eibmultiread.c
eibread_SOURCES      = eibread.c
eibstatus_SOURCES    = eibstatus.c
eibtrace_SOURCES     = eibtrace.c
eibtrace_LDADD       = $(LDADD) -lm
readmemory_SOURCES   = readmemory.c
resetdevice_SOURCES  = resetdevice.c
writememory_SOURCES  = writememory.c
decode_SOURCES       = decode.c
decode_LDADD         = $(LDADD) -lm
firereads_SOURCES    = firereads.c
search_SOURCES       = search.c

# PHP samples (legacy, need client_lib/php/eibnetmux.php in PHP's include_path)
EXTRA_DIST = README.md Changelog php/Changelog php/readgroup.php php/writegroup.php php/getstatus.php
