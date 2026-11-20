<?php
if( $argc < 5 ) {
  printf( "Usage: writegroup.php <hostname> <group> <eis> <value> [group eis value ...]\n" );
  exit( -1 );
}

include( "eibnetmux.php" );

$c = new eibnetmux( "php_client", $argv[1], 4390 );

$idx = 2;
while( $idx < $argc ) {
  if( $idx >= $argc -1 ) {
  	printf( "Error - you need to specify eis type and value to send to group $argv[$idx]\n" );
  	exit( -2 );
  } else if( $idx +2 >= $argc ) {
  	printf( "Error - no value specified to send to group $argv[$idx]\n" );
  	exit( -2 );
  }
  printf( "Opening group $argv[$idx], eis type " . $argv[$idx +1] . "\n" );
  $group = new KNXgroup( $argv[$idx], $argv[$idx +1] );
  printf( "Going to write " . $argv[$idx +2] . " ... " );
  $r = $group->write( $c, $argv[$idx +2] );
  printf( "done\n" );
  print_r( $r );
  
  $value = $group->read( $c );
  print "New value of $argv[$idx]: $value\n";

  $idx += 3;
}

$c->close();

exit( 0 );
?>
