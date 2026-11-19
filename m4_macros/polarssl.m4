# POLARSSL_LEN_TYPE
# -----------------
AC_DEFUN([POLARSSL_LEN_TYPE],
[AC_CACHE_CHECK([parameter type PolarSSL is using for lengths],
  polarssl_cv_check_len,
AC_LANG_WERROR
[AC_COMPILE_IFELSE([AC_LANG_PROGRAM([#include <polarssl/dhm.h>
],
                                    [int len;
                                     dhm_context dhm;
                                     unsigned char *buf;
                                     dhm_calc_secret( &dhm, buf, &len );])],
                   [polarssl_cv_check_len=int],
                   [polarssl_cv_check_len=size_t])])
if test $polarssl_cv_check_len = int; then
  AC_DEFINE(POLARSSL_LENGTH_TYPE, 1,
            [Define to 1 if your PolarSSL uses int for lengths.])
fi
])# POLARSSL_LEN_TYPE

# POLARSSL_HAVEGE_RANDOM
# ----------------------
AC_DEFUN([POLARSSL_HAVEGE_RANDOM],
[AC_CACHE_CHECK([PolarSSL has havege_random],
  polarssl_cv_havege_random,
[AC_COMPILE_IFELSE([AC_LANG_PROGRAM([#include <polarssl/havege.h>
],
                                    [havege_state hs;
                                     char *buf;
                                     havege_random( &hs, buf, 128 );])],
                   [polarssl_cv_havege_random=yes],
                   [polarssl_cv_havege_random=no])])
if test $polarssl_cv_havege_random = yes; then
  AC_DEFINE(POLARSSL_USE_HAVEGE_RANDOM, 1,
            [Define to 1 if your PolarSSL has havege_random.])
fi
])# POLARSSL_HAVEGE_RANDOM
