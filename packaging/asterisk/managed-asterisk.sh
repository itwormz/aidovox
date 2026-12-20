#!/bin/sh
set -eu

config=/asterisk-config
child=
trap 'if [ -n "$child" ]; then kill "$child" 2>/dev/null || true; wait "$child" || true; fi; exit 0' TERM INT
umask 077

changed() {
    ! cmp -s "$config/manager.conf" /etc/asterisk/manager.conf ||
        if [ -f "$config/pjsip.conf" ]; then
            ! cmp -s "$config/pjsip.conf" /etc/asterisk/pjsip.conf
        else
            [ -s /etc/asterisk/pjsip.conf ]
        fi
}

while [ ! -s "$config/manager.conf" ]; do sleep 1; done
while :; do
    cp "$config/manager.conf" /etc/asterisk/manager.conf
    if [ -f "$config/pjsip.conf" ]; then
        cp "$config/pjsip.conf" /etc/asterisk/pjsip.conf || : > /etc/asterisk/pjsip.conf
    else
        : > /etc/asterisk/pjsip.conf
    fi

    asterisk -f &
    child=$!
    while kill -0 "$child" 2>/dev/null; do
        sleep 2
        if changed && asterisk -rx 'core show channels count' | grep -q '^0 active channels'; then
            kill "$child"
            break
        fi
    done
    wait "$child" || true
    child=
    sleep 1
done
