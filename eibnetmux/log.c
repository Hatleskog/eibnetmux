/*
 * eibnetmux - eibnet/ip multiplexer
 * Copyright (C) 2006-2009 Urs Zurbuchen <going_nuts@users.sourceforge.net>
 * Modified 2026 by Espen Hatleskog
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
 */

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <sys/types.h>
#include <string.h>
#include <strings.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <syslog.h>
#include <time.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <netinet/in.h>
#include <pthread.h>

#include "eibnetmux.h"
#include "include/log.h"


/*
 * Global variables
 */
void    *logModuleMain = NULL;
void    *logModuleConfig = NULL;
void    *logModuleEIBnetClient = NULL;
void    *logModuleEIBDServer = NULL;
void    *logModuleEIBnetServer = NULL;
void    *logModuleSocketServer = NULL;


/*
 * Local variables
 *
 * Built-in replacement for the zLogger library: one standard destination
 * (file:, syslog: or udp:) plus an optional in-memory ring buffer that is
 * dumped to the standard destination on SIGUSR2.
 */
typedef struct {
    const char  *name;
} sLogModule;

typedef enum { destFile, destSyslog, destUDP } eLogDest;

static unsigned int     logLevel;
static unsigned int     ringLevel;
static eLogDest         destType = destFile;
static FILE             *destFile_fp = NULL;
static int              destUDP_sock = -1;
static struct sockaddr_in destUDP_addr;
static char             *ringBuf = NULL;        // circular buffer of '\0' terminated lines
static size_t           ringSize = 0;
static size_t           ringPos = 0;
static int              ringWrapped = 0;
static pthread_mutex_t  logLock = PTHREAD_MUTEX_INITIALIZER;   // serializes output & ring buffer

static sLogModule       modMain             = { "Main" };
static sLogModule       modConfig           = { "Config" };
static sLogModule       modEIBnetClient     = { "EIBnet/IP Client" };
static sLogModule       modEIBDServer       = { "EIBD Server" };
static sLogModule       modEIBnetServer     = { "EIBnet/IP Server" };
static sLogModule       modSocketServer     = { "TCP Server" };


/*
 * Local functions
 */
static const char   *levelName( unsigned int level );
static void         logOutput( unsigned int level, const char *line_with_time, const char *line_no_time );
static void         ringAppend( const char *line );


/*
 * messages
 */
static char *messages[] = {
    /* msgInitPth           */      "Unable to initialize pth library - aborting: %s",
    /* msgInitThread        */      "Unable to create required thread: %s",
    /* msgInitNetwork       */      "Unable to retrieve my own IP address",
    /* msgInitDaemon        */      "Unable to switch to daemon mode - aborting: %s",
    /* msgConfigRead        */      "Unable to read security definition file '%s': %d - %s",
    /* msgConfigSection     */      "Unknown section at line %d: %s",
    /* msgConfigSyntax      */      "Syntax error on line %d: %s",
    /* msgConfigAddrType    */      "Invalid security type on line %d: '%s'",
    /* msgConfigAddress     */      "Invalid network address on line %d: '%s'",
    /* msgConfigMask        */      "Invalid network mask on line %d: '%s' (use a dotted mask such as 255.255.255.0)",
    /* msgConfigLineTooLong */      "Line %d too long - skipped",
    /* msgConfigLevelDup    */      "Authorisation level %d defined more than once - later definition ignored",
    /* msgConfigLevelUndef  */      "Authorisation level %d for user '%s' not defined - ignored",
    /* msgConfigLevelInvalid */     "Authorisation level '%s' invalid on line %d - must be a positive number",
    /* msgConfigHashInvalid */      "Password hash on line %d contains invalid characters",
    /* msgConfigDHMRead     */      "Unable to read DHM parameter file '%s': %s",
    /* msgConfigDHM_MPI     */      "Error parsing DHM value in file '%s': %x",
    /* msgConfigSecurity    */      "New security definitions loaded and activated",
    /* msgConfigSecurityError */    "Error in new security definitions - keeping current set",
    /* msgConfigNoAuth      */      "Section [%s] is not supported (client authentication was removed in 2.0.4) - line %d ignored",
    /* msgSwitchPersonality */      "Unable to switch personality (%s %s) - aborting: %s",
    /* msgPidFile           */      "Unable to create pid file '%s': %s",
    /* msgStartup           */      "eibnetmux Ver. %s started",
    /* msgStartupEIBnetServer */    "EIBnet/IP Server started",
    /* msgStartupEIBClient  */      "Client started",
    /* msgStartupTCPServer  */      "TCP Server started",
    /* msgStartupUnixServer */      "Unix Socket Server started",
    /* msgStartupEIBDServer */      "EIBD Server started",
    /* msgShutdown          */      "Shutdown",
    /* msgMemory            */      "Out of memory: %s",
    /* msgEIBnetClientSuspend */    "Client connection suspended",
    /* msgEIBnetClientActive */     "Client connection activated",
    /* msgEIBnetClientNoAddress */  "Client cannot determine valid source ip address to communicate with server - connection cannot be established (%d)",
    /* msgEIBnetClientHeartbeat */  "Heartbeat failure - connection closed",
    /* msgEIBnetSourceIPFixed */    "Netlink support missing - using fixed source address and putting '%s' in all EIBnet/IP packets",
    /* msgEIBnetNoSourceIP  */      "Unable to determine valid source ip address to communicate with peer (%d)",
    /* msgEIBnetSocket      */      "Creating socket failed: %d",
    /* msgEIBnetTunnelEstablished */ "Tunnelling connection established with %s",
    /* msgEIBnetLoopbackEstablished */ "Tunnelling connection established, looping back to myself",
    /* msgEIBnetBadServer   */      "Invalid config for EIBnet/IP server: %s - could not resolve",
    /* msgEIBnetNoClientConnection */ "Unable to establish EIBnet/IP connection to remote server - bad config",
    /* msgEIBnetNoMCast     */      "Unable to activate multicast receiver - searching will not work (%d - %s)",
    /* msgEIBnetBadType     */      "Unsupported connection type requested: %s",
    /* msgEIBnetTypeBlocked */      "Client connection currently on type %02x - request for type %02x (%s) blocked - other clients still active",
    /* msgEIBnetMonitorActive */    "Bus monitoring activated - blocking all standard EIBnet/IP clients, no guarantee on what happens to socket clients!",
    /* msgIpAddress         */      "My IP address: %s",
    /* msgFrameSent         */      "Frame sent to %s:%d - %s",
    /* msgFrameReceived     */      "Frame received from: %s:%d - %s",
    /* msgSocketNoneAvailable */    "All sockets in use - declined",
    /* msgSocketInitError   */      "Initialisation timed out (%d seconds) - aborting socket connection",
    /* msgSocketThreadTwice */      "Tried to start SocketFromBus() twice",
    /* msgSocketConnection  */      "Connection request from %s:%d",
    /* msgSocketEstablished */      "Socket connection established: #%d",
    /* msgSocketConnectionClosed */ "Connection %d: Client closed connection - terminating socket connection",
    /* msgSocketConnectionError */  "Connection %d: Error receiving data (%d) - terminating socket connection",
    /* msgSocketBadPacket   */      "Connection %d: Malformed request - too short",
    /* msgSocketBadCommand  */      "Connection %d: Unknown command: %c",
    /* msgSocketUnexpectedClose */  "Connection %d: Unexpectedly closed by client - aborting",
    /* msgSocketNoData      */      "Connection %d: No data received - timeout (%d seconds).",
    /* msgSocketSendAborted */      "Connection %d: Could not send data to socket client: %s",
    /* msgSocketCommand     */      "Connection %d: Command request: %s 0x%08x",
    /* msgSocketIdentifier  */      "Connection %d: Identified as '%s'",
    /* msgSocketAuthenticate*/      "Connection %d: Authenticate user '%s'",
    /* msgSocketUnauthorised */     "Connection %d: Not authorised for '%s'",
    /* msgSocketAuthNoUser  */      "Connection %d: Unknown user '%s' or wrong password",
    /* msgSocketDHMinit     */      "Connection %d: Missing DHM prime for key exchange",
    /* msgSocketDHMFailure  */      "Connection %d: DHM failure (%08x) [%s]",
    /* msgSocketBadParam    */      "Connection %d: Bad parameter (%s)",
    /* msgSocketReadData    */      "Connection %d: %d bytes received: %s",
    /* msgSocketResult      */      "Connection %d: %s - %s",
    /* msgSocketRequestHeader */    "Connection %d: Request header received: %s",
    /* msgSocketStatusInfo  */      "Connection %d: Status info: %s %s",
    /* msgSocketForward     */      "Connection %d: Forwarding %s",
    /* msgEIBDNoneAvailable */      "All client connections in use - declined",
    /* msgEIBDThreadTwice   */      "Tried to start EIBD forwarded twice",
    /* msgEIBDSendAborted   */      "Connection %d: Could not send data packet to client: %s",
    /* msgEIBDRequestHeader */      "Connection %d: Request header received: %s- %s",
    /* msgEIBDReset         */      "Connection %d: Reset",
    /* msgEIBDConGroupMon   */      "Connection %d: Group monitor %s",
    /* msgEIBDConGroup      */      "Connection %d: New group connection, address=%s %s",
    /* msgEIBDConBroadcast  */      "Connection %d: New broadcast %s",
    /* msgEIBDConMonitor    */      "Connection %d: New monitor (%s)",
    /* msgEIBDNotImplemented */     "Connection %d: Command %04x not implemented",
    /* msgEIBDBadCommand    */      "Connection %d: Bad command %s (%04x) received",
    /* msgEIBDBadPacket     */      "Connection %d: Request header too short - %d bytes",
    /* msgEIBDResponse      */      "Connection %d: Response: %s",
    /* msgTCPNoListener     */      "Unable to start TCP listener: %s",
    /* msgTCPConnection     */      "Unable to accept TCP connection: %s",
    /* msgUnixFileExists    */      "'%s' already exists - unable to create listening socket (%d - %s)",
    /* msgUnixNoListener    */      "Unable to start socket listener: %s",
    /* msgUnixConnection    */      "Unable to accept socket connection: %s",
    /* msgSecurityBlock     */      "Blocked request from %s:%d (rule %d)",
    /* msgInternalQueue     */      "WARNING: Tried to remove request from queue although it hasn't been handled by all threads. Possible memory leak!",
    /* msgTransportConnection */    "Transport connection: %s",
    /* msgSecurityNoRule    */      "Blocked request from %s:%d (no matching rule)",
    /* msgSecurityClosed    */      "Connection %d from %s closed: not allowed by the reloaded security rules",
    /* msgConfigNoSecurityFile */   "Reload requested, but no security file was given (-S) - nothing to reload",
    /* msgSecurityBlockUnix */      "Blocked request from the unix socket (as 127.0.0.1, rule %d)",
    /* msgSecurityNoRuleUnix */     "Blocked request from the unix socket (as 127.0.0.1, no matching rule)",
    /* msgSecurityMaxAuth   */      "Blocked request from %s:%d (maxauth deny)",
    /* msgSecurityRights    */      "Connection %d from %s: rights changed from %s to %s by the reloaded security rules",
    /* msgSecurityDevMgmt   */      "Device management request from %s refused: needs 'allow', has '%s'",
    /* msgSecurityDevMgmtClosed */  "Device management connection %d from %s closed: the reloaded security rules do not give it 'allow'",
    /* msgSocketConnectionUnix */   "Connection request on the unix socket",
    /* msgSecurityMgmtRefused */    "Connection %d from %s: management command refused (needs 'admin' in [clients])",
    /* msgEIBnetNoAck       */      "No acknowledgement on %s (channel %d) - disconnected",
};


char *logInit( void )
{
    logModuleMain         = &modMain;
    logModuleConfig       = &modConfig;
    logModuleEIBnetClient = &modEIBnetClient;
    logModuleEIBDServer   = &modEIBDServer;
    logModuleEIBnetServer = &modEIBnetServer;
    logModuleSocketServer = &modSocketServer;
    return( NULL );
}


const char *logGetName( void *l )
{
    return( (l != NULL) ? ((sLogModule *)l)->name : "-" );
}


void logSetLevel( unsigned int level )
{
    logLevel = level;
}


void logSetRingLevel( unsigned int level )
{
    ringLevel = level;
}


static int syslogFacility( const char *name )
{
    static const struct { const char *name; int facility; } facilities[] = {
        { "user", LOG_USER }, { "mail", LOG_MAIL }, { "daemon", LOG_DAEMON }, { "auth", LOG_AUTH },
        { "lpr", LOG_LPR }, { "news", LOG_NEWS }, { "uucp", LOG_UUCP }, { "cron", LOG_CRON },
        { "authpriv", LOG_AUTHPRIV }, { "ftp", LOG_FTP }, { NULL, 0 }
    };
    int     loop;

    for( loop = 0; facilities[loop].name != NULL; loop++ ) {
        if( strcasecmp( name, facilities[loop].name ) == 0 ) return( facilities[loop].facility );
    }
    if( strncasecmp( name, "local", 5 ) == 0 && name[5] >= '0' && name[5] <= '7' && name[6] == '\0' ) {
        return( LOG_LOCAL0 + ((name[5] - '0') << 3) );
    }
    return( -1 );
}


char *logSetDest( char *dest, int ringsize )
{
    static char     errbuf[256];
    char            host[256];
    char            *colon;
    struct hostent  *he;
    int             facility;

    if( dest == NULL ) return( "no log destination" );
    if( strcasecmp( dest, "stderr" ) == 0 || strcasecmp( dest, "stderr:" ) == 0 ) {
        // e.g. under systemd (Type=simple): stderr goes to the journal
        destType = destFile;
        destFile_fp = stderr;
        setvbuf( destFile_fp, NULL, _IOLBF, 0 );
    } else if( strncasecmp( dest, "file:", 5 ) == 0 ) {
        destType = destFile;
        if( (destFile_fp = fopen( &dest[5], "a" )) == NULL ) {
            snprintf( errbuf, sizeof( errbuf ), "unable to open log file: %s", strerror( errno ));
            return( errbuf );
        }
        setvbuf( destFile_fp, NULL, _IOLBF, 0 );
    } else if( strncasecmp( dest, "syslog:", 7 ) == 0 ) {
        destType = destSyslog;
        if( (facility = syslogFacility( &dest[7] )) < 0 ) return( "unknown syslog facility" );
        openlog( "eibnetmux", LOG_ODELAY, facility );
    } else if( strncasecmp( dest, "udp:", 4 ) == 0 ) {
        destType = destUDP;
        snprintf( host, sizeof( host ), "%s", &dest[4] );
        if( (colon = strrchr( host, ':' )) == NULL ) return( "udp destination must be udp:host:port" );
        *colon++ = '\0';
        memset( &destUDP_addr, 0, sizeof( destUDP_addr ));
        destUDP_addr.sin_family = AF_INET;
        destUDP_addr.sin_port = htons( atoi( colon ));
        if( (he = gethostbyname( host )) == NULL || he->h_addrtype != AF_INET ) return( "unknown udp log host" );
        memcpy( &destUDP_addr.sin_addr, he->h_addr_list[0], sizeof( destUDP_addr.sin_addr ));
        if( (destUDP_sock = socket( PF_INET, SOCK_DGRAM, IPPROTO_UDP )) < 0 ) return( "unable to create udp log socket" );
        fcntl( destUDP_sock, F_SETFL, O_NONBLOCK );
    } else {
        return( "unknown log destination type (use file:, syslog:, udp: or stderr)" );
    }

    if( ringsize > 0 ) {
        ringSize = (size_t)ringsize * 1024;
        if( (ringBuf = calloc( 1, ringSize )) == NULL ) return( "out of memory for ring buffer" );
    }
    return( NULL );
}


unsigned int logGetLevel( void )
{
    return( logLevel );
}


unsigned int logGetRingLevel( void )
{
    return( ringLevel );
}


static const char *levelName( unsigned int level )
{
    switch( level ) {
        case zlogLevelInfo:     return( "INF" );
        case zlogLevelVerbose:  return( "INF" );
        case zlogLevelWarning:  return( "WRN" );
        case zlogLevelError:    return( "ERR" );
        case zlogLevelCritical: return( "CRT" );
        case zlogLevelFatal:    return( "FAT" );
        case zlogLevelUser:     return( "USR" );
        case zlogLevelDebug:    return( "DEB" );
        case zlogLevelTrace:    return( "TRC" );
        case zlogLevelCustom0:  return( "TRS" );
        case zlogLevelCustom1:  return( "TRT" );
        case zlogLevelCustom2:  return( "TRE" );
        case zlogLevelCustom3:  return( "MEM" );
        default:                return( "UNK" );
    }
}


static int syslogPriority( unsigned int level )
{
    switch( level ) {
        case zlogLevelWarning:  return( LOG_WARNING );
        case zlogLevelError:    return( LOG_ERR );
        case zlogLevelCritical: return( LOG_CRIT );
        case zlogLevelFatal:    return( LOG_ALERT );
        case zlogLevelInfo:
        case zlogLevelVerbose:
        case zlogLevelUser:     return( LOG_INFO );
        default:                return( LOG_DEBUG );
    }
}


static void logOutput( unsigned int level, const char *line_with_time, const char *line_no_time )
{
    switch( destType ) {
        case destFile:
            if( destFile_fp != NULL ) fprintf( destFile_fp, "%s\n", line_with_time );
            break;
        case destSyslog:
            syslog( syslogPriority( level ), "%s", line_no_time );
            break;
        case destUDP:
            if( destUDP_sock >= 0 ) {
                sendto( destUDP_sock, line_with_time, strlen( line_with_time ), 0,
                        (struct sockaddr *)&destUDP_addr, sizeof( destUDP_addr ));
            }
            break;
    }
}


static void ringAppend( const char *line )
{
    size_t  len, loop;

    if( ringBuf == NULL ) return;
    len = strlen( line ) + 1;
    if( len > ringSize ) return;
    for( loop = 0; loop < len; loop++ ) {
        ringBuf[ringPos++] = line[loop];
        if( ringPos >= ringSize ) {
            ringPos = 0;
            ringWrapped = 1;
        }
    }
}


static void vlog( void *l, unsigned int level, int msgid, const char *fmt, va_list ap )
{
    char            text[2048];
    char            line[2200];
    char            *body;
    struct timeval  tv;
    struct tm       tm;
    int             n;

    if( ((logLevel | ringLevel) & level) == 0 ) return;

    vsnprintf( text, sizeof( text ), fmt, ap );
    gettimeofday( &tv, NULL );
    localtime_r( &tv.tv_sec, &tm );
    n = snprintf( line, sizeof( line ), "%04d/%02d/%02d %02d:%02d:%02d.%03d - ",
                  tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec,
                  (int)(tv.tv_usec / 1000) );
    body = &line[n];
    snprintf( body, sizeof( line ) - n, "%s - %d - %s - %s", levelName( level ), msgid, logGetName( l ), text );

    pthread_mutex_lock( &logLock );
    if( logLevel & level ) logOutput( level, line, body );
    if( ringLevel & level ) ringAppend( line );
    pthread_mutex_unlock( &logLock );
}


void log_message( void *l, unsigned int level, int msgid, ... )
{
    char        *msg;
    va_list     ap;
    
    va_start( ap, msgid );
    
    // - message
    if( msgid == -1 ) {
        // debug message
        msg = va_arg( ap, char * );
    } else {
        msg = messages[msgid];
    }
    vlog( l, level, msgid, msg, ap );
    va_end( ap );
}


void logDump( void *l )
{
    static const char   *banner[] = { "*********************", "* Dumping debug log *", "*********************",
                                      "*********************", "* Debug dump end    *", "*********************" };
    char                line[2200];
    size_t              pos, n;
    int                 loop;

    // banner and dump always go to the standard destination, regardless of log level
    pthread_mutex_lock( &logLock );
    for( loop = 0; loop < 3; loop++ ) logOutput( zlogLevelInfo, banner[loop], banner[loop] );
    if( ringBuf != NULL && (ringWrapped || ringPos > 0) ) {
        pos = ringPos;
        if( ringWrapped ) {
            // oldest data starts at ringPos; skip the partial line that was overwritten
            while( ringBuf[pos] != '\0' ) pos = (pos + 1) % ringSize;
            pos = (pos + 1) % ringSize;
        } else {
            pos = 0;
        }
        while( pos != ringPos ) {
            for( n = 0; ringBuf[pos] != '\0' && pos != ringPos; pos = (pos + 1) % ringSize ) {
                if( n < sizeof( line ) - 1 ) line[n++] = ringBuf[pos];
            }
            line[n] = '\0';
            if( pos != ringPos ) pos = (pos + 1) % ringSize;    // skip terminator
            if( n > 0 ) logOutput( zlogLevelDebug, line, line );
        }
    }
    for( loop = 3; loop < 6; loop++ ) logOutput( zlogLevelInfo, banner[loop], banner[loop] );
    pthread_mutex_unlock( &logLock );
}
