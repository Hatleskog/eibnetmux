#
# eibnetmux - eibnet/ip multiplexer
# Modified 2026 by Espen Hatleskog
#

AUTOMAKE_OPTIONS = foreign
ACLOCAL_AMFLAGS = -I m4_macros

MAINTAINERCLEANFILES    = Makefile.in aclocal.m4 configure config.h.in eibnetmux-*.*.tar.gz

if MINIMAL_BUILD
BUILDDIRS = 
else
BUILDDIRS = eibnetmux webmon
endif

SUBDIRS = client_lib $(BUILDDIRS) doc

EXTRA_DIST = Changelog INSTALL README ToDo README.md CHANGES.md COPYING docs contrib test
