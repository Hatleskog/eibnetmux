/*
 * writememory - write eib device memory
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
 * \example writememory.c
 * 
 * Demonstrates usage of the EIBnetmux write device memory.
 */

/*!
 * \cond DeveloperDocs
 * \brief writememory - write eib device memory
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
#include <errno.h>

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
    fprintf( stderr, "%s [options] <device address> <offset> <filename>\n", basename( prog ));
    fprintf( stderr, "options:\n" );
    fprintf( stderr, "  -s server           name of eibnetmux server (default: <search>)\n" );
    fprintf( stderr, "  -u user             name of user (default: -)\n" );
    fprintf( stderr, "  -q                  no verbose output (default: no)\n\n" );
    fprintf( stderr, "<device address> is knx device address either as x.y.z or 16-bit integer\n" );
    fprintf( stderr, "<offset> where to start writing\n" );
    fprintf( stderr, "<filename> data to write (raw binary data)\n" );
    fprintf( stderr, "\n" );
    fprintf( stderr, "WARNING:\n" );
    fprintf( stderr, "Using this function may rend the addressed device irreversibly damaged\n" );
    fprintf( stderr, "or cause it to malfunction! Use at your own risk!\n" );
}


int main( int argc, char **argv )
{
    int             show_usage;
    uint16_t        knxaddress = 0;
    char            *user = NULL;
    char            pwd[255];
    char            *server = NULL;
    unsigned char   *buffer = NULL;
    int             enmx_version;
    int             c;
    int             quiet = 0;
    int             value_integer;
    int             x;
    int             y;
    int             z;
    int             offset;
    int             length = 0;
    size_t          readbytes = 0;
    FILE            *fptr = NULL;
    
    // get parameters
    show_usage = FALSE;
    opterr = 0;
    while( ( c = getopt( argc, argv, "s:u:q" )) != -1 ) {
        switch( c ) {
            case 's':
                server = strdup( optarg );
                break;
            case 'u':
                user = strdup( optarg );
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
    
    if( optind == argc -3 ) {
        // knx device address
        if( strchr( argv[optind], '.' ) == NULL ) {
            if( sscanf( argv[optind], "%d", &value_integer ) != 1 ) {
                show_usage = TRUE;
            } else {
                knxaddress = value_integer & 0xffff;
            }
        } else {
            if( sscanf( argv[optind], "%d.%d.%d", &x, &y, &z ) != 3 ) {
                show_usage = TRUE;
            } else {
                knxaddress = ((x & 0x0f) << 12) + ((y & 0x0f) << 8) + (z & 0xff);
            }
        }
        optind++;
        
        // memory start address
        if( strchr( argv[optind], 'x' ) == NULL ) {
            if( sscanf( argv[optind], "%d", &offset ) != 1 ) {
                show_usage = TRUE;
            }
        } else {
            if( sscanf( argv[optind], "0x%x", &offset ) != 1 ) {
                show_usage = TRUE;
            } 
        }
        optind++;
        
        if( argv[optind] != NULL ) {
            fptr = fopen( argv[optind], "rb" );
            if( fptr == NULL ) {
                show_usage = TRUE;
                fprintf( stderr, "Cannot open data file '%s': %s\n", argv[optind], strerror( errno ));
            } else {
                fseek( fptr, 0, SEEK_END );
                length = ftell( fptr );
                if( length == -1 ) {
                    show_usage = TRUE;
                    perror( "Cannot get file length of data file " );
                }
                rewind( fptr );
                if( length == 0 ) {
                    show_usage = TRUE;
                    fprintf( stderr, "Empty file ?\n" );
                }
            }
        } else {
            show_usage = TRUE;
        }
    } else {
        show_usage = TRUE;
    }
    
    if( show_usage == TRUE ) {
        Usage( argv[0] );
        exit( -1 );
    }
    
    if( (enmx_version = enmx_init()) != ENMX_VERSION_API ) {
        fprintf( stderr, "Incompatible eibnetmux API version (%d, expected %d)\n", enmx_version, ENMX_VERSION_API );
        exit( -8 );
    }
    
    sock_con = enmx_open( server, "writememory" );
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
            enmx_close( sock_con );
            exit( -6 );
        }
        if( enmx_auth( sock_con, user, pwd ) != 0 ) {
            fprintf( stderr, "Authentication failure\n" );
            enmx_close( sock_con );
            exit( -3 );
        }
    }
    if( quiet == 0 ) {
        printf( "Connection established\n" );
    }
    
    buffer = calloc(length, 1);
    if( buffer == NULL) {
        fprintf( stderr, "Cannot allocate memory for buffer\n");
        enmx_close( sock_con );
        exit( -8 );
    }
    
    readbytes = fread( buffer, 1, length, fptr );
    fclose( fptr );
    if( readbytes < length ) {
        perror( "Error reading data file " );
        enmx_close( sock_con );
        exit( -9 );
    }
    
    if( enmx_L7_connect( sock_con, knxaddress ) < 0 ) {
        fprintf( stderr, "Layer 7 connect to device failed: %s\n", enmx_errormessage( sock_con ));
        enmx_close( sock_con );
        exit( -4 );
    }

    if( quiet == 0 ) {
        printf( "Layer 7 connect to %s (0x%x) established\n", argv[optind-2], knxaddress );
    }

    c = enmx_L7_writememory( sock_con, knxaddress, offset, length, buffer );
    if( c != length) {
        fprintf( stderr, "Layer 7 write memory error: %s write %d of %d bytes\n", enmx_errormessage( sock_con ), c, length );
        length = c;
    }

    if( quiet == 0 ) {
        printf( "Writeing device memory from 0x%04x to 0x%04x\n", offset, offset + length -1 );
    }

    if( enmx_L7_disconnect( sock_con, knxaddress ) < 0 ) {
        fprintf( stderr, "Layer 7 disconnect from device failed: %s\n", enmx_errormessage( sock_con ));
    }
    if( quiet == 0 ) {
        printf( "Disconnect from Layer 7\n");
    }
    
    enmx_close( sock_con );

    exit( 0 );
}
