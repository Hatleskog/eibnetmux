#
# eibnetmux - eibnet/ip multiplexer
# Modified 2026 by Espen Hatleskog
#

AUTOMAKE_OPTIONS = foreign

MAINTAINERCLEANFILES    = Makefile.in aclocal.m4 configure config.h.in eibnetmux-*.*.tar.gz

if BUILD_SAMPLES
SAMPLEDIRS = client_samples
else
SAMPLEDIRS = 
endif

if MINIMAL_BUILD
BUILDDIRS = 
else
BUILDDIRS = eibnetmux $(SAMPLEDIRS) webmon
endif

SUBDIRS = client_lib $(BUILDDIRS) doc

EXTRA_DIST = Changelog INSTALL README.md CHANGES.md COPYING docs contrib test
