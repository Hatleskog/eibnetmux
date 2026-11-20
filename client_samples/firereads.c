/*
 * firereads - fire loads of read requests to eib
 * 
 * eibnetmux - eibnet/ip multiplexer
 * Copyright (C) 2006-2009 Urs Zurbuchen <going_nuts@users.sourceforge.net>
 * Modified 2026 by Espen Hatleskog (part of the eibnetmux fork, see README.md)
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
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
 *
 */
 
/*!
 * \example firereads.c
 * 
 * Fire a load of read requests to eib bus without waiting for replies.
 */

/*!
 * \cond DeveloperDocs
 * \brief firereads - fire loads of read requests to bus
 */

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <libgen.h>
#include <string.h>
#include <getopt.h>
#include <time.h>

#include <eibnetmux/enmx_lib.h>
#include <mylib.h>

#define  FALSE          0
#define  TRUE           1


/*
 * Global variables
 */
ENMX_HANDLE     sock_con = 0;
unsigned char   conn_state = 0;


/*
 * local function declarations
 */
static void     Usage( char *prog );

static void Usage( char *prog )
{
    fprintf( stderr, "%s [options] <group address> ...\n", basename( prog ));
    fprintf( stderr, "options:\n" );
    fprintf( stderr, "  -s server           name of eibnetmux server (default: <search>)\n" );
    fprintf( stderr, "  -r repetitions      number of times to fire read requests (default: 1)\n" );
    fprintf( stderr, "  -u user             name of user (default: -)\n" );
    fprintf( stderr, "  -q                  no verbose output (default: no)\n\n" );
    fprintf( stderr, "<group address> is knx group address either as x/y/z or 16-bit integer\n" );
}


int main( int argc, char **argv )
{
    int             show_usage;
    uint16_t        knxaddress = 0;
    char            *user = NULL;
    char            pwd[255];
    char            *server = NULL;
    int             enmx_version;
    int             c;
    int             quiet = 0;
    int             repetitions = 1;
    int             loop;
    int             startarg;
    int             value_integer;
    
    // get parameters
    show_usage = FALSE;
    opterr = 0;
    while( ( c = getopt( argc, argv, "r:s:u:q" )) != -1 ) {
        switch( c ) {
            case 's':
                server = strdup( optarg );
                break;
            case 'u':
                user = strdup( optarg );
                break;
            case 'r':
                repetitions = atoi( optarg );
                break;
            case 'q':
                quiet = 1;
                break;
            default:
                fprintf( stderr, "Invalid option: %c\n", c );
                Usage( argv[0] );
                exit( -1 );
        }
    }
    
    if( optind == argc || repetitions < 1 ) {
        Usage( argv[0] );
        exit( -1 );
    }
    
    // read data from bus
    if( (enmx_version = enmx_init()) != ENMX_VERSION_API ) {
        fprintf( stderr, "Incompatible eibnetmux API version (%d, expected %d)\n", enmx_version, ENMX_VERSION_API );
        exit( -8 );
    }
    
    sock_con = enmx_open( server, "firereads" );
    if( sock_con < 0 ) {
        fprintf( stderr, "Connect to eibnetmux failed: %s\n", enmx_errormessage( sock_con ));
        exit( -2 );
    }
    if( quiet == 0 ) {
        printf( "Connecting to eibnetmux server on '%s'\n", enmx_gethost( sock_con ));
    }
    
    // authenticate
    if( user != NULL ) {
        if( getpassword( pwd ) != 0 ) {
            fprintf( stderr, "Error reading password - cannot continue\n" );
            exit( -6 );
        }
        if( enmx_auth( sock_con, user, pwd ) != 0 ) {
            fprintf( stderr, "Authentication failure\n" );
            exit( -3 );
        }
    }
    if( quiet == 0 ) {
        printf( "Connection established\n" );
    }
    
    startarg = optind;
    for( loop = 0; loop < repetitions; loop++ ) {
        optind = startarg;
        while( optind < argc ) {
            // knx group address
            if( strchr( argv[optind], '/' ) == NULL ) {
                if( sscanf( argv[optind], "%d", &value_integer ) != 1 ) {
                    show_usage = TRUE;
                    break;
                } else {
                    knxaddress = value_integer & 0xffff;
                }
            } else {
                if( (knxaddress = enmx_getaddress( argv[optind] )) == 0xffff ) {
                    show_usage = TRUE;
                    break;
                }
            }
            
            // fire read request
            printf( "%05d %-8s %04x ", loop, argv[optind], knxaddress );
            if( enmx_readrequest( sock_con, knxaddress ) != 0 ) {
                printf( "failed" );
            }
            printf( "\n" );
            
            optind++;
        }
    }
    
    if( show_usage == TRUE ) {
        Usage( basename( argv[0] ));
        exit( -1 );
    }
    
    enmx_close( sock_con );

    exit( 0 );
}
