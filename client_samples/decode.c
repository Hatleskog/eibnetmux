/*
 * decode - decode eib packet from command line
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
 * \example decode.c
 * 
 * Demonstrates usage of the EIBnetmux monitoring function.
 * 
 * It produces a trace of requests seen on the KNX bus.
 */

/*!
 * \cond DeveloperDocs
 * \brief decode - decode eib packet from command line
 */

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <libgen.h>
#include <getopt.h>
#include <time.h>
#include <arpa/inet.h>

#include <eibnetmux/enmx_lib.h>
#include <mylib.h>

/*
 * EIB constants
 */
#define EIB_CTRL_LENGTHTABLE                    0x00
#define EIB_CTRL_LENGTHBYTE                     0x80
#define EIB_CTRL_DATA                           0x00
#define EIB_CTRL_POLL                           0x40
#define EIB_CTRL_REPEAT                         0x00
#define EIB_CTRL_NOREPEAT                       0x20
#define EIB_CTRL_ACK                            0x00
#define EIB_CTRL_NONACK                         0x10
#define EIB_CTRL_PRIO_LOW                       0x0c
#define EIB_CTRL_PRIO_HIGH                      0x04
#define EIB_CTRL_PRIO_ALARM                     0x08
#define EIB_CTRL_PRIO_SYSTEM                    0x00
#define EIB_NETWORK_HOPCOUNT                    0x70
#define EIB_DAF_GROUP                           0x80
#define EIB_DAF_PHYSICAL                        0x00
#define EIB_LL_NETWORK                          0x70
#define T_GROUPDATA_REQ                         0x00
#define A_READ_VALUE_REQ                        0x0000
#define A_WRITE_VALUE_REQ                       0x0080
#define A_RESPONSE_VALUE_REQ                    0x0040

/**
 * cEMI Message Codes
 **/
#define L_BUSMON_IND            0x2B
#define L_RAW_IND               0x2D
#define L_RAW_REQ               0x10
#define L_RAW_CON               0x2F
#define L_DATA_REQ              0x11
#define L_DATA_CON              0x2E
#define L_DATA_IND              0x29
#define L_POLL_DATA_REQ         0x13
#define L_POLL_DATA_CON         0x25
#define M_PROP_READ_REQ         0xFC
#define M_PROP_READ_CON         0xFB
#define M_PROP_WRITE_REQ        0xF6
#define M_PROP_WRITE_CON        0xF5
#define M_PROP_INFO_IND         0xF7
#define M_RESET_REQ             0xF1
#define M_RESET_IND             0xF0


/*
 * Global variables
 */
ENMX_HANDLE     sock_con = 0;
unsigned char   conn_state = 0;


/*
 * EIB request frame
 */
typedef struct __attribute__((packed)) {
    uint8_t  headersize;
    uint8_t  version;
    uint16_t servicetype;
    uint16_t totalsize;
} EIBNETIP_HEADER;

typedef struct __attribute__((packed)) {
    uint8_t  structlength;
    uint8_t  channelid;
    uint8_t  sequencecounter;
    uint8_t  status;
} EIBNETIP_COMMON_CONNECTION_HEADER;

typedef struct __attribute__((packed)) {
    uint8_t  code;
    uint8_t  zero;
    uint8_t  ctrl;
    uint8_t  ntwrk;
    uint16_t saddr;
    uint16_t daddr;
    uint8_t  length;
    uint8_t  tpci;
    uint8_t  apci;
    uint8_t  data[16];
} CEMIFRAME;

typedef struct {
    uint8_t  data[16];
} CEMIDATA;


typedef enum _eDecodeType {
    decodeAuto,
    decodeFull,
    decodeCemi,
    decodeUnknown,
} eDecodeType;

/*
 * local function declarations
 */
static void          Usage( char *progname );
static void          doFullFrame( int argc, char **argv, int optind );
static void          doCemiFrame( int argc, char **argv, int optind );
static char         *knx_physical( uint16_t phy_addr );
static char         *knx_group( uint16_t grp_addr );
static unsigned char fromHex( char *ptr );
static eDecodeType   getDecodeType( char **argv, int optind );


static void Usage( char *progname )
{
    fprintf( stderr, "Usage: %s [options] <hexdump>\n"
                     "where:\n"
                     "  hexdump                              hexdump of packet, e.g. 2e 00 bc f0 11 09 19 05 02 00 80 00\n"
                     "\n"
                     "options:\n"
                     "  -c                                   force cemiframe only\n"
                     "  -f                                   force full EIBnet/IP frame\n"
                     "\n", basename( progname ));
}


int main( int argc, char **argv )
{
    eDecodeType             decode_type;
    int                     c;
    char **                 hdump;
    int                     count;
    int                     start;
    
    decode_type = decodeAuto;
    opterr = 0;
    while( ( c = getopt( argc, argv, "cf" )) != -1 ) {
        switch( c ) {
            case 'c':
                decode_type = decodeCemi;
                break;
            case 'f':
                decode_type = decodeFull;
                break;
            default:
                fprintf( stderr, "Invalid option: %c\n", c );
                Usage( argv[0] );
                exit( -1 );
        }
    }
    if( optind == argc ) {
        Usage( argv[0] );
        exit( -1 );
    }
    
    if( (argc - optind) == 1 ) {
        char    *ptr;
        char    *token;
        // hexdump comes as one parameter - break it up
        hdump = (char **)malloc( strlen( argv[optind] ) / 2 * sizeof( char * ));
        ptr = argv[optind];
        for( count = 0; ; count++ ) {
            token = strtok( ptr, " " );
            if( token == NULL ) break;
            hdump[count] = strdup( token );
            ptr = NULL;
        }
        start = 0;
    } else {
        hdump = argv;
        count = argc;
        start = optind;
    }
    
    if( decode_type == decodeAuto ) {
        decode_type = getDecodeType( hdump, start );
    }
    
    if( decode_type == decodeFull ) {
        doFullFrame( count, hdump, start );
    } else if( decode_type == decodeCemi ) {
        doCemiFrame( count, hdump, start );
    } else {
        fprintf( stderr, "Unknown packet type - cannot decode\n" );
    }
    
    return( 0 );
}


static eDecodeType getDecodeType( char **argv, int optind )
{
    if( strcmp( argv[optind], "06" ) == 0 || strcmp( argv[optind], "6" ) == 0 ) {
        return( decodeFull );
    } else if( strcmp( argv[optind], "11" ) == 0 || strcmp( argv[optind], "29" ) == 0 || strcasecmp( argv[optind], "2e" ) == 0 ) {
        return( decodeCemi );
    } else {
        return( decodeUnknown );
    }
}


static void doFullFrame( int argc, char **argv, int optind )
{
    EIBNETIP_HEADER                     header_frame;
    EIBNETIP_COMMON_CONNECTION_HEADER   header_tunnel;
    int                                 loop;
    int                                 need;
    
    need = sizeof( EIBNETIP_HEADER );
    if( argc < optind + need ) {
        fprintf( stderr, "Not enough data for EIBnet/IP header (need %d, got %d)\n", need, argc - optind );
        return;
    }
    memset( &header_frame, '\0', sizeof( header_frame ));           // shut-up compiler complaining about uninitialised values
    memset( &header_tunnel, '\0', sizeof( header_tunnel ));         // shut-up compiler complaining about uninitialised values
    for( loop = 0; loop < need; loop++ ) {
        switch( loop ) {
            case 0:
                header_frame.headersize = fromHex( argv[optind+loop] );
                break;
            case 1:
                header_frame.version = fromHex( argv[optind+loop] );
                break;
            case 2:
                header_frame.servicetype = fromHex( argv[optind+loop] ) << 8;
                break;
            case 3:
                header_frame.servicetype |= fromHex( argv[optind+loop] );
                break;
            case 4:
                header_frame.totalsize = fromHex( argv[optind+loop] ) << 8;
                break;
            case 5:
                header_frame.totalsize |= fromHex( argv[optind+loop] );
                break;
        }
    }
    optind += need;
    
    need = sizeof( EIBNETIP_COMMON_CONNECTION_HEADER );
    if( argc < optind + need ) {
        fprintf( stderr, "Not enough data for tunnel header (need %d, got %d)\n", need, argc - optind );
        return;
    }
    for( loop = 0; loop < need; loop++ ) {
        switch( loop ) {
            case 0:
                header_tunnel.structlength = fromHex( argv[optind+loop] );
                break;
            case 1:
                header_tunnel.channelid = fromHex( argv[optind+loop] );
                break;
            case 2:
                header_tunnel.sequencecounter = fromHex( argv[optind+loop] );
                break;
            case 3:
                header_tunnel.status = fromHex( argv[optind+loop] );
                break;
        }
    }
    optind += need;
    
    if( header_frame.servicetype == 0x420 ) {
        printf( "tunnel %02x (%3d/%02x) - ", header_tunnel.channelid, header_tunnel.sequencecounter, header_tunnel.status );
        doCemiFrame( argc, argv, optind );
    } else {
        printf( "unknown (%04x)\n", header_frame.servicetype );
    }
}


static void doCemiFrame( int argc, char **argv, int optind )
{
    CEMIFRAME       cemiframe;
    int             loop;
    int             need;
    char            *eis_types;
    struct tm       *ltime;
    int             hour;
    int             minute;
    int             seconds;
    unsigned char   value[20];
    uint32_t        *p_int = 0;
    double          *p_real;
    
    need = sizeof( CEMIFRAME ) - sizeof( cemiframe.data );
    if( argc < optind + need ) {
        fprintf( stderr, "Not enough data for cemi frame (need %d, got %d)\n", need, argc - optind );
        return;
    }
    for( loop = 0; loop < need; loop++ ) {
        switch( loop ) {
            case 0:
                cemiframe.code = fromHex( argv[optind+loop] );
                break;
            case 1:
                cemiframe.zero = fromHex( argv[optind+loop] );
                break;
            case 2:
                cemiframe.ctrl = fromHex( argv[optind+loop] );
                break;
            case 3:
                cemiframe.ntwrk = fromHex( argv[optind+loop] );
                break;
            case 4:
                cemiframe.saddr = fromHex( argv[optind+loop] ) << 8;
                break;
            case 5:
                cemiframe.saddr |= fromHex( argv[optind+loop] );
                break;
            case 6:
                cemiframe.daddr = fromHex( argv[optind+loop] ) << 8;
                break;
            case 7:
                cemiframe.daddr |= fromHex( argv[optind+loop] );
                break;
            case 8:
                cemiframe.length = fromHex( argv[optind+loop] );
                if( argc < optind + cemiframe.length -1 ) {
                    fprintf( stderr, "Not enough data for cemi frame data (need %d, got %d)\n", cemiframe.length -1, argc - optind - need );
                    return;
                }
                need += cemiframe.length -1;
                break;
            case 9:
                cemiframe.tpci = fromHex( argv[optind+loop] );
                break;
            case 10:
                cemiframe.apci = fromHex( argv[optind+loop] );
                break;
            default:
                cemiframe.data[loop -11] = fromHex( argv[optind+loop] );
                break;
        }
    }
    optind += need;
    
    printf( "%8s  ", knx_physical( cemiframe.saddr ));
    if( cemiframe.code == L_DATA_REQ ) {
        printf( "REQ " );
    } else if( cemiframe.code == L_DATA_CON ) {
        printf( "CON " );
    } else if( cemiframe.code == L_DATA_IND ) {
        printf( "IND " );
    } else if( cemiframe.code == L_BUSMON_IND ) {
        printf( "MON " );
    } else {
        printf( " %02x ", cemiframe.code );
    }
    if( cemiframe.ctrl & EIB_CTRL_PRIO_LOW ) {
        printf( "low" );
    } else if( cemiframe.ctrl & EIB_CTRL_PRIO_HIGH ) {
            printf( "hgh" );
    } else if( cemiframe.ctrl & EIB_CTRL_PRIO_SYSTEM ) {
            printf( "sys" );
    } else if( cemiframe.ctrl & EIB_CTRL_PRIO_ALARM ) {
            printf( "alm" );
    }
    if( cemiframe.ctrl & EIB_CTRL_REPEAT ) {
        printf( " r" );
    } else {
        printf( "  " );
    }
    if( cemiframe.ctrl & EIB_CTRL_ACK ) {
        printf( "k " );
    } else {
        printf( "  " );
    }
    if( cemiframe.apci & A_WRITE_VALUE_REQ ) {
        printf( "W " );
    } else if( cemiframe.apci & A_RESPONSE_VALUE_REQ ) {
        printf( "A " );
    } else {
        printf( "R " );
    }
    printf( "%8s", (cemiframe.ntwrk & EIB_DAF_GROUP) ? knx_group( cemiframe.daddr ) : knx_physical( cemiframe.daddr ));
    if( cemiframe.apci & (A_WRITE_VALUE_REQ | A_RESPONSE_VALUE_REQ) ) {
        printf( " : " );
        p_int = (uint32_t *)value;
        p_real = (double *)value;
        switch( cemiframe.length ) {
            case 1:     // EIS 1, 2, 7, 8
                enmx_frame2value( 1, &cemiframe, value );
                printf( "%s | ", (*p_int == 0) ? "off" : "on" );
                enmx_frame2value( 2, &cemiframe, value );
                printf( "%d | ", *p_int );
                enmx_frame2value( 7, &cemiframe, value );
                printf( "%d | ", *p_int );
                enmx_frame2value( 8, &cemiframe, value );
                printf( "%d", *p_int );
                eis_types = "1, 2, 7, 8";
                break;
            case 2:     // 6, 13, 14
                enmx_frame2value( 6, &cemiframe, value );
                printf( "%d%% | %d", *p_int * 100 / 255, *p_int );
                enmx_frame2value( 13, &cemiframe, value );
                if( *p_int >=  0x20 && *p_int < 0x7f ) {
                    printf( " | %c", *p_int );
                    eis_types = "6, 14, 13";
                } else {
                    eis_types = "6, 14";
                }
                break;
            case 3:     // 5, 10
                enmx_frame2value( 5, &cemiframe, value );
                printf( "%.2f | ", *p_real );
                enmx_frame2value( 10, &cemiframe, value );
                printf( "%d", *p_int );
                eis_types = "5, 10";
                break;
            case 4:     // 3, 4
                enmx_frame2value( 3, &cemiframe, value );
                seconds = *p_int;
                hour = seconds / 3600;
                seconds %= 3600;
                minute = seconds / 60;
                seconds %= 60;
                printf( "%02d:%02d:%02d | ", hour, minute, seconds );
                enmx_frame2value( 4, &cemiframe, value );
                ltime = gmtime( (time_t *)p_int );
                if( ltime != NULL ) {
                    printf( "%04d/%02d/%02d", ltime->tm_year + 1900, ltime->tm_mon +1, ltime->tm_mday );
                } else {
                    printf( "inval date" );
                }
                eis_types = "3, 4";
                break;
            case 5:     // 9, 11, 12
                enmx_frame2value( 11, &cemiframe, value );
                printf( "%d | ", *p_int );
                enmx_frame2value( 9, &cemiframe, value );
                printf( "%.2f", *p_real );
                enmx_frame2value( 12, &cemiframe, value );
                // printf( "12: <->" );
                eis_types = "9, 11, 12";
                break;
            default:    // 15
                // printf( "%s", string );
                eis_types = "15";
                break;
        }
        if( cemiframe.length == 1 ) {
            printf( " (%s", hexdump( &cemiframe.apci, 1, 1 ));
        } else {
            printf( " (%s", hexdump( (unsigned char *)(&cemiframe.apci) +1, cemiframe.length -1, 1 ));
        }
        printf( " - eis types: %s)", eis_types );
    }
    printf( "\n" );
}


/*
 * Return representation of physical device KNX address as string
 */
static char *knx_physical( uint16_t phy_addr )
{
        static char     textual[64];
        int             area;
        int             line;
        int             device;
        
        // phy_addr = ntohs( phy_addr );
        
        area = (phy_addr & 0xf000) >> 12;
        line = (phy_addr & 0x0f00) >> 8;
        device = phy_addr & 0x00ff;
        
        sprintf( textual, "%d.%d.%d", area, line, device );
        return( textual );
}


/*
 * Return representation of logical KNX group address as string
 */
static char *knx_group( uint16_t grp_addr )
{
        static char     textual[64];
        int             top;
        int             sub;
        int             group;
        
        // grp_addr = ntohs( grp_addr );
        
        top = (grp_addr & 0x7800) >> 11;
        sub = (grp_addr & 0x0700) >> 8;
        group = grp_addr & 0x00ff;
        sprintf( textual, "%d/%d/%d", top, sub, group );
        return( textual );
}


/*
 * convert from hex ascii to integer
 */
static unsigned char fromHex( char *ptr )
{
    unsigned char   c;
    unsigned char   h;
    unsigned char   l;
    
    c = (unsigned char)*ptr;
    c = tolower( c );
    if( !isxdigit( c )) {
        return( 0 );
    }
    h = (isalpha( c )) ? (c - 'a' + 10) : (c - '0');
    h <<= 4;
    ptr++;
    
    c = (unsigned char)*ptr;
    c = tolower( c );
    if( !isxdigit( c )) {
        return( 0 );
    }
    l = (isalpha( c )) ? (c - 'a' + 10) : (c - '0');
    
    return( h | l );
}
