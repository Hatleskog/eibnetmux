/*
 * eibnetmux - eibnet/ip multiplexer
 * Copyright (C) 2026 Espen Hatleskog
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 * client library: minimal replacements for the GNU Pth calls used by the
 * enmx_pth_*() functions. GNU Pth is no longer available, so these functions
 * now use plain blocking POSIX I/O with poll()-based timeouts. They keep their
 * names and behaviour (timeouts, error codes) for existing client programs.
 *
 * All functions are static, so nothing named pth_* is exported from
 * libeibnetmux (no clash with a program that still links a real libpth).
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 */

#ifndef ENMX_PTHCOMPAT_H_
#define ENMX_PTHCOMPAT_H_

#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>

typedef struct timeval  pth_time_t;
typedef struct {
    struct timeval  deadline;
    int             status;
} *pth_event_t;

#define PTH_EVENT_TIME          1
#define PTH_STATUS_PENDING      0
#define PTH_STATUS_OCCURRED     1
#define PTH_FREE_ALL            1

static inline pth_time_t pth_time( long sec, long usec )
{
    pth_time_t  t;

    t.tv_sec = sec + usec / 1000000;
    t.tv_usec = usec % 1000000;
    return( t );
}

static inline pth_event_t pth_event( unsigned long spec, pth_time_t t )
{
    pth_event_t ev = calloc( 1, sizeof( *ev ));

    (void)spec;
    if( ev != NULL ) {
        ev->deadline = t;
        ev->status = PTH_STATUS_PENDING;
    }
    return( ev );
}

static inline int pth_event_status( pth_event_t ev )
{
    return( (ev != NULL) ? ev->status : PTH_STATUS_PENDING );
}

static inline int pth_event_free( pth_event_t ev, int mode )
{
    (void)mode;
    free( ev );
    return( 1 );
}

/* returns 1 = ready, 0 = timeout (event marked as occurred), -1 = error */
static inline int _enmx_wait_fd( int fd, short events, pth_event_t ev )
{
    struct pollfd   p;
    struct timeval  now;
    long long       ms;
    int             rc;

    p.fd = fd;
    p.events = events;
    p.revents = 0;
    do {
        if( ev != NULL ) {
            gettimeofday( &now, NULL );
            ms = (long long)(ev->deadline.tv_sec - now.tv_sec) * 1000 + (ev->deadline.tv_usec - now.tv_usec) / 1000;
            if( ms < 0 ) ms = 0;
            if( ms > INT_MAX ) ms = INT_MAX;
        } else {
            ms = -1;
        }
        rc = poll( &p, 1, (int)ms );
    } while( rc == -1 && errno == EINTR );
    if( rc == 0 ) {
        if( ev != NULL ) ev->status = PTH_STATUS_OCCURRED;
        errno = EINTR;              /* Pth reports an occurred event as EINTR */
        return( 0 );
    }
    return( (rc < 0) ? -1 : 1 );
}

static inline ssize_t pth_read_ev( int fd, void *buf, size_t n, pth_event_t ev )
{
    if( _enmx_wait_fd( fd, POLLIN, ev ) <= 0 ) return( -1 );
    return( read( fd, buf, n ));
}

static inline ssize_t pth_read( int fd, void *buf, size_t n )
{
    ssize_t rc;

    while( (rc = read( fd, buf, n )) == -1 && errno == EINTR ) ;
    return( rc );
}

static inline ssize_t pth_write_ev( int fd, const void *buf, size_t n, pth_event_t ev )
{
    const char  *p = buf;
    size_t      done = 0;
    ssize_t     rc;

    while( done < n ) {
        if( _enmx_wait_fd( fd, POLLOUT, ev ) <= 0 ) return( (done > 0) ? (ssize_t)done : -1 );
        rc = write( fd, p + done, n - done );
        if( rc < 0 ) {
            if( errno == EINTR || errno == EAGAIN ) continue;
            return( (done > 0) ? (ssize_t)done : -1 );
        }
        done += rc;
    }
    return( (ssize_t)done );
}

static inline ssize_t pth_write( int fd, const void *buf, size_t n )
{
    return( pth_write_ev( fd, buf, n, NULL ));
}

static inline int pth_connect( int fd, const struct sockaddr *addr, socklen_t len )
{
    return( connect( fd, addr, len ));
}

static inline ssize_t pth_sendto( int fd, const void *buf, size_t n, int flags, const struct sockaddr *to, socklen_t tolen )
{
    return( sendto( fd, buf, n, flags, to, tolen ));
}

static inline ssize_t pth_recvfrom_ev( int fd, void *buf, size_t n, int flags, struct sockaddr *from, socklen_t *fromlen, pth_event_t ev )
{
    if( _enmx_wait_fd( fd, POLLIN, ev ) <= 0 ) return( -1 );
    return( recvfrom( fd, buf, n, flags, from, fromlen ));
}

static inline int pth_sigmask( int how, const sigset_t *set, sigset_t *oset )
{
    return( sigprocmask( how, set, oset ) == 0 );
}

static inline int pth_usleep( unsigned int usec )
{
    struct timespec req;

    req.tv_sec = usec / 1000000;
    req.tv_nsec = (usec % 1000000) * 1000;
    while( nanosleep( &req, &req ) == -1 && errno == EINTR ) ;
    return( 0 );
}

#endif /*ENMX_PTHCOMPAT_H_*/
