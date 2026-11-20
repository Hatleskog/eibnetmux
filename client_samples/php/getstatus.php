<?php
if( $argc < 2 ) {
	printf( "Usage: readgroup.php <hostname> [...]\n" );
	exit( -1 );
}

include( "eibnetmux.php" );

$c = new eibnetmux( "php_client", "", 4390 );

for( $idx = 1; $idx < $argc; $idx++ ) {
	$c->open( $argv[$idx], 4390 );
	$state = $c->mgmt_getstatus();
	printf( "Server $argv[$idx]:\n" );
	print_r( $state );
	$c->close();
}

exit( 0 );
?>
