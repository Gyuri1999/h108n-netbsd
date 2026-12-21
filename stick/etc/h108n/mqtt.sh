# mqtt.sh -- sourced by apply, mqtt-ha and the web page (after the settings).
# MQTT_MODE=local: this router's own broker (mosquitto); remote: another
# broker (MQTT_HOST, e.g. the one of Home Assistant).
MQ_HOST=127.0.0.1
[ "$MQTT_MODE" = remote ] && MQ_HOST=$MQTT_HOST
MQ_ID=${MQTT_ID:-h108n}

# mq mosquitto_pub|mosquitto_sub [their options]: with host, port, login
mq() {
	_c=$1; shift
	set -- -h "$MQ_HOST" -p "${MQTT_PORT:-1883}" "$@"
	if [ -n "$MQTT_USER" ] && [ -s /mnt/etc/h108n/mqtt.pass ]; then
		set -- "$@" -u "$MQTT_USER" -P "$(cat /mnt/etc/h108n/mqtt.pass)"
	fi
	$_c "$@"
}

# set_setting VAR value: change one line of the settings file
set_setting() {
	_f=/mnt/etc/h108n/settings
	touch $_f
	{ grep -v "^$1=" $_f; printf "%s='%s'\n" "$1" "$2"; } > $_f.tmp && mv $_f.tmp $_f
}
