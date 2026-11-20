<?php
if( $argc < 4 ) {
  printf( "Usage: readgroup.php <hostname> <group> <eis> [group eis ...]\n" );
  exit( -1 );
}

include( "eibnetmux.php" );

$c = new eibnetmux( "php_client", $argv[1], 4390 );

$idx = 2;
while( $idx < $argc ) {
  $eis = ($idx +1 >= $argc) ? 1 : $argv[$idx +1];
  $group = new KNXgroup( $argv[$idx], $eis );

  $value = $group->read( $c );
  print "Value of $argv[$idx]: $value\n";

  $idx += 2;
}

$c->close();

exit( 0 );
?>
