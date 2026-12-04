#!/bin/sh
# Run by pacman after every LibreWolf install or update (see /etc/pacman.d/hooks/libreduck.hook):
# puts the LibreDuck name, logo and policies back.
/usr/local/lib/libreduck/rebrand.sh
install -Dm644 /usr/local/lib/libreduck/policies.json /etc/librewolf/policies/policies.json
