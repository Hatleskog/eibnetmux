/*
 * eibnetmux - eibnet/ip multiplexer
 * Copyright (C) 2006-2009 Urs Zurbuchen <going_nuts@users.sourceforge.net>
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

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <arpa/inet.h>

#include "include/pthcompat.h"

#include "eibnetmux.h"
#include "include/log.h"
#include "include/eibnetip_private.h"


#define THIS_MODULE NULL

/*
 * local functions
 */
static int      eibNetIpSendWithWait( void *system, EIBNETIP_CONNECTION *conn, int sock, EIBNETIP_HPAI *receiver, uint16_t service_type, uint8_t *senddata, uint16_t data_size );


/**
 * extract cemi data from eibnet/ip receive buffer, beginning at actual start of cemi part
 **/
void eibCemiExtract( CEMI_L_DATA_MESSAGE *cemi, uint8_t *rcvdata )
{
    cemi->mc = rcvdata[0];
    
    if( cemi->mc == L_DATA_REQ || cemi->mc == L_DATA_CON || cemi->mc == L_DATA_IND ) {
        cemi->addil = rcvdata[1];
        if( cemi->addil > 0 ) {
            cemi->addi = &rcvdata[2];
        }
        cemi->ctrl1   = rcvdata[2+ cemi->addil];
        cemi->ctrl2   = rcvdata[2+ cemi->addil +1];
        cemi->saddr   = (uint16_t)rcvdata[2+ cemi->addil +2];
        cemi->daddr   = (uint16_t)rcvdata[2+ cemi->addil +4];
        cemi->datal   = rcvdata[2+ cemi->addil +6];
        cemi->data    = &rcvdata[2+ cemi->addil +8]; // siemens ip router sends 00 before actual data
    }
}


/*
 * clear entry in connection table
 */
void eibNetClearConnection( EIBNETIP_CONNECTION *conn, int init )
{
    if( conn == NULL ) {
        return;
    }
    
    conn->connectionid         = 0;
    conn->channelid            = 0;
    conn->sequencecounter_rcv  = 0;
    conn->sequencecounter_sent = 0;
    conn->connectiontype       = 0;
    conn->connectioninfo       = 0;
    conn->lastHeartBeat        = 0;
    conn->status               = E_NO_ERROR;
    conn->knxaddress           = 0;
    memset( &conn->hpai, 0, sizeof( EIBNETIP_HPAI ));
    memset( &conn->hpaiControl, 0, sizeof( EIBNETIP_HPAI ));
    conn->connectSrcIp         = 0;
    conn->connectSrcPort       = 0;
    conn->loopback             = loopbackUndefined;
    conn->nextsend.tv_sec      = 0;
    conn->nextsend.tv_usec     = 0;
    conn->counter              = 0;
    conn->threadid             = 0;
    
    /*
    $$$ BUG: if eibNetIpSendWithWait() is waiting, the following will remove data from under its feet
    if( conn->mtxResponse  != 0 ) free( conn->mtxResponse );
    if( conn->condResponse != 0 ) free( conn->condResponse );
    conn->mtxResponse          = NULL;
    conn->condResponse         = NULL;
    */
    
    if( init != 0 ) {
        conn->mtxResponse      = NULL;
        conn->condResponse     = NULL;
    }
}


/*
 * setupSignalling
 * 
 * initialize mutex & condition variable to enable signalling receiption of acknowledgement
 */
void setupSignalling( void *system, uint8_t channelid )
{
    EIBNETIP_CONNECTION *contable;
    
    contable = (system == EIBNETIP_CLIENT) ? clientcon : eibcon;
    
    contable[channelid].mtxResponse  = allocMemory( system, sizeof( pth_mutex_t ), "Mutex" );
    contable[channelid].condResponse = allocMemory( system, sizeof( pth_cond_t ), "Conditional");
    
    pth_mutex_init( contable[channelid].mtxResponse );
    pth_cond_init( contable[channelid].condResponse );
}


/*
 * releaseSignalling
 * 
 * release memory allocated for signalling
 */
void releaseSignalling( void *system, uint8_t channelid )
{
    EIBNETIP_CONNECTION *contable;
    
    contable = (system == EIBNETIP_CLIENT) ? clientcon : eibcon;
    
    if( contable[channelid].mtxResponse != NULL ) free( contable[channelid].mtxResponse );
    if( contable[channelid].condResponse != NULL ) free( contable[channelid].condResponse );

    contable[channelid].mtxResponse = NULL;
    contable[channelid].condResponse = NULL;
}


/*
 * eibNetIpSendControl
 * 
 * send eibnet/ip frame over control connection
 */
int eibNetIpSendControl( void *system, EIBNETIP_CONNECTION *conn, EIBNETIP_HPAI *receiver, uint16_t service_type, uint8_t *senddata, uint16_t data_size )
{
    if( conn == NULL || conn->mtxResponse == NULL || conn->condResponse == NULL ) {
        eibNetIpSend( system, (system == EIBNETIP_SERVER) ? sock_eibserver : sock_eibclient_control, receiver, service_type, senddata, data_size );
        return( 0 );
    } else {
        return( eibNetIpSendWithWait( system, conn, (system == EIBNETIP_SERVER) ? sock_eibserver : sock_eibclient_control, receiver, service_type, senddata, data_size ));
    }
}


/*
 * eibNetIpSendData
 * 
 * send eibnet/ip frame over data connection (usually tunneling frames)
 */
int eibNetIpSendData( void *system, EIBNETIP_CONNECTION *conn, EIBNETIP_HPAI *receiver, uint16_t service_type, uint8_t *senddata, uint16_t data_size )
{
    if( conn == NULL || conn->mtxResponse == NULL || conn->condResponse == NULL ) {
        eibNetIpSend( system, (system == EIBNETIP_SERVER) ? sock_eibserver : sock_eibclient_data, receiver, service_type, senddata, data_size );
        return( 0 );
    } else {
        return( eibNetIpSendWithWait( system, conn, (system == EIBNETIP_SERVER) ? sock_eibserver : sock_eibclient_data, receiver, service_type, senddata, data_size ));
    }
}


/*
 * eibNetIpSend
 * 
 * sends EIBnet/IP packet to client or server
 * first adds appropriate header
 *
 * sends *senddata of length data_size (without eibnetip header size!!) with service type
 * service_type to endpoint receiver
 * according to protocol stated in HPAI either tcp or udp is used
 **/
void eibNetIpSend( void *module, int sock, EIBNETIP_HPAI *receiver, uint16_t service_type, uint8_t *senddata, uint16_t data_size )
{
    EIBNETIP_PACKET         *p;
    socklen_t               dest_len;
    struct sockaddr_in      dest;
    uint16_t                len;
    char                    *dump;
    char                    ip_text[BUFSIZE_IPADDR];
    
    // prepare EIBNET/IP packet
    len = HEADER_SIZE_10 + data_size;
    p = allocMemory( module, len, "Send request" );
    p->head.headersize  = HEADER_SIZE_10;
    p->head.version     = EIBNETIP_VERSION_10;
    p->head.servicetype = htons( service_type );
    p->head.totalsize   = htons( len );
    if( senddata != NULL && data_size > 0 ) {
        memcpy( &p->data, senddata, data_size );
    }

    switch( receiver->hostprotocol ) {
        case IPV4_UDP:
            // send UDP packet
            // UDPSendData( ( uint8_t *) &p, p.head.totalsize, &udph, &iph );
            bzero( (void *)&dest, sizeof( dest ));
            dest.sin_family = AF_INET;
            dest.sin_addr.s_addr = receiver->ip;
            dest.sin_port = receiver->port;
            dest_len = sizeof( dest );
            pth_sendto( sock, (void *)p, len, 0 /* flags */, (struct sockaddr *)&dest, dest_len );
            // log
            dump = hexdump( module, p, len );
            if( module == EIBNETIP_CLIENT ) {
                    logTraceClient( module, msgFrameSent, ip_addr( receiver->ip, ip_text ), ntohs( receiver->port ), dump );
            } else if( module == EIBNETIP_SERVER ) {
                    logTraceServer( module, msgFrameSent, ip_addr( receiver->ip, ip_text ), ntohs( receiver->port ), dump );
            }
            free( dump );
            break;
        case IPV4_TCP:
            logDebug( module, "TCP currently not supported..." );
            break;
        default:
            logDebug( module, "Unsupported hostprotocol:0x%02x", receiver->hostprotocol );
            break;  
    }
    free( p );
}


/*
 * eibNetIpSendWithWait
 * 
 * send request and wait for response
 */
static int eibNetIpSendWithWait( void *system, EIBNETIP_CONNECTION *conn, int sock, EIBNETIP_HPAI *receiver, uint16_t service_type, uint8_t *senddata, uint16_t data_size )
{
    pth_event_t     ev_wakeup;
    time_t          secs;
    uint8_t         retries;
    int             rc;
    
    rc = -1;
    for( retries = 0; retries < MAX_RESENDS; retries++ ) {
        secs = time( NULL ) + ACKNOWLEDGEMENT_TIMEOUT;
        ev_wakeup = pth_event( PTH_EVENT_TIME, pth_time( secs, 0 ));
        pth_mutex_acquire( conn->mtxResponse, FALSE, NULL );

        eibNetIpSend( system, sock, receiver, service_type, senddata, data_size );

        pth_cond_await( conn->condResponse, conn->mtxResponse, ev_wakeup );
        pth_mutex_release( conn->mtxResponse );
        
        if( pth_event_status( ev_wakeup ) != PTH_STATUS_OCCURRED ) {
            // ack received
            rc = 0;
            retries = MAX_RESENDS;
        }
        pth_event_free( ev_wakeup, PTH_FREE_ALL );
    }
                    
    return( rc );
}


/*
 * eibNetServerDistribute
 * 
 * tunneling request was received from eib
 * forward to all connected clients
 * acks are handled by normal receiver eibNetIpServer()
 */
void eibNetDistribute( void *system, EIBNETIP_QUEUE *pQueue, uint8_t connid )
{
    EIBNETIP_COMMON_CONNECTION_HEADER       *conn_head;
    EIBNETIP_HPAI                           hpai_client;
    unsigned char                           *request;
    int                                     length;
    EIBNETIP_CONNECTION                     *conn;
    
    // only send to active conncections
    if( system == EIBNETIP_SERVER ) {
        conn = &eibcon[connid];
        if( eibcon[connid].channelid == 0 ) {
            pQueue->pending_eibnet &= ~(1 << connid);
            return;
        }
    } else {
        conn = &clientcon[connid];
        if( clientcon[connid].channelid == 0 ) {
            pQueue->pending_client &= ~(1 << connid);
            return;
        }
    }
    
    // prepare request packet
    length = pQueue->len - sizeof( EIBNETIP_HEADER );
    request = allocMemory( system, length, "Req distribute" );
    conn_head = (EIBNETIP_COMMON_CONNECTION_HEADER *) request;
    conn_head->structlength    = sizeof( EIBNETIP_COMMON_CONNECTION_HEADER );
    conn_head->channelid       = conn->channelid;
    conn_head->sequencecounter = conn->sequencecounter_sent;
    conn_head->status          = E_NO_ERROR;

    // add tunnel data to request packet
    memcpy( &request[sizeof( EIBNETIP_COMMON_CONNECTION_HEADER )],
            &pQueue->data[sizeof( EIBNETIP_HEADER ) + sizeof( EIBNETIP_COMMON_CONNECTION_HEADER )],
            length - sizeof( EIBNETIP_COMMON_CONNECTION_HEADER ));
    
    // prepare receiver information
    hpai_client.structlength = sizeof( EIBNETIP_HPAI );
    hpai_client.hostprotocol = conn->hpai.hostprotocol;
    hpai_client.ip           = conn->hpai.ip;
    hpai_client.port         = conn->hpai.port;
    
    // finally, send tunneling request without waiting for any response
    // statsTotalSent++;
    if( system == EIBNETIP_SERVER ) {
        eibNetIpSend( EIBNETIP_SERVER, sock_eibserver, &hpai_client, TUNNELLING_REQUEST, request, length );
    } else {
        eibNetIpSend( EIBNETIP_CLIENT, sock_eibclient_data, &conn->hpai, TUNNELLING_REQUEST, request, length );
    }

    free( request );
}
