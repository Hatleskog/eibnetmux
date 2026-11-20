#
# eibnetmux - eibnet/ip multiplexer
# Modified 2026 by Espen Hatleskog
#

AUTOMAKE_OPTIONS = foreign

MAINTAINERCLEANFILES    = Makefile.in clib.doxyfile dev.doxyfile devdoc userdoc doxy.log
CLEANFILES = userdoc.tar.bz2 devdoc.tar.bz2 php_doc.tar.bz2 doxy.log

EXTRA_DIST = clib.doxyfile.in dev.doxyfile.in \
			 footer.html header.html maindoc_en.txt style_en.css \
			 images/eibnetmux_logo.png \
			 eibnetmux_protocol.odt

if DOXYGEN_AVAILABLE
C_DOC = c_doc
else
C_DOC = 
endif

if PHPDOC_AVAILABLE
PHP_DOC = php_doc
else
PHP_DOC = 
endif

all: $(C_DOC) $(PHP_DOC)

# The documentation is created in the build directory (doc/) and not installed.
c_doc:
	$(DOXYGEN) clib.doxyfile
	tar cjf userdoc.tar.bz2 userdoc/html
	@rm -rf userdoc
	@echo "C client library documentation: $(abs_builddir)/userdoc.tar.bz2"

# developer documentation (internal functions too): make dev_doc
dev_doc:
	$(DOXYGEN) dev.doxyfile
	tar cjf devdoc.tar.bz2 devdoc/html
	@rm -rf devdoc
	@echo "C client library developer documentation: $(abs_builddir)/devdoc.tar.bz2"

# phpDocumentor 3 syntax (not tested in the fork)
php_doc:
	$(PHPDOC) -f $(abs_top_srcdir)/client_lib/php/eibnetmux.php -t php_doc --title "eibnetmux PHP client library"
	tar cjf php_doc.tar.bz2 php_doc
	@rm -rf php_doc
	@echo "PHP client library documentation: $(abs_builddir)/php_doc.tar.bz2"

clean-local:
	-rm -rf userdoc devdoc php_doc

.PHONY: c_doc dev_doc php_doc
