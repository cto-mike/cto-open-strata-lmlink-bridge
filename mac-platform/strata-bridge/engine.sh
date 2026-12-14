#!/bin/bash
# Strata Bridge engine
# Links Strata-installed GGUF models into LM Studio's model library via
# symlinks, so LM Studio indexes them and Bionic can use them over LM Link.
#
# Safety: symlinks only. Model files are never copied, moved, or modified.
# Only symlinks that point inside ~/Documents/Strata/Models are ever removed.
#
# Usage: engine.sh <command> [args]
#   scan             raw eligible-model list (machine readable)
#   list             human-readable eligible-model list
#   status           bridge state + linked files + available models
#   enable [family]  link the chosen/selected model into LM Studio
#   disable          remove all bridge symlinks
#   select <family>  choose the active model (re-links if bridge is on)
#   uninstall        disable + delete all Strata Bridge settings

set -u
export PATH=/usr/bin:/bin:/usr/sbin:/sbin:$PATH

STRATA_MODELS="$HOME/Documents/Strata/Models"
LMS_MODELS="$HOME/.lmstudio/models"
BRIDGE_ROOT="$LMS_MODELS/strata-bridge"
STATE_DIR="$HOME/Library/Application Support/StrataBridge"
STATE_FILE="$STATE_DIR/state"

get_state() {
	[ -f "$STATE_FILE" ] && sed -n "s/^$1=//p" "$STATE_FILE" | tail -n 1
}

set_state() { # key value
	local k="$1" v="$2" tmp
	mkdir -p "$STATE_DIR"
	tmp="$(mktemp)"
	[ -f "$STATE_FILE" ] && grep -v "^$k=" "$STATE_FILE" > "$tmp" 2>/dev/null
	echo "$k=$v" >> "$tmp"
	mv "$tmp" "$STATE_FILE"
}

is_gguf() { [ -f "$1" ] && [ "$(head -c 4 "$1")" = "GGUF" ]; }

# scan: one line per eligible model:
#   ELIGIBLE|family|prefix|shards|bytes|has_mmproj
# Eligible = complete split GGUF set (all shards present, each with a .done
# marker and a valid GGUF magic), excluding Strata-internal artifacts.
scan() {
	if [ ! -d "$STRATA_MODELS" ]; then
		echo "ERR|Strata models folder not found: $STRATA_MODELS"
		return 1
	fi
	local dir f base prefix idx total i sfile size sum mp family ok m
	for dir in "$STRATA_MODELS"/*/; do
		[ -d "$dir" ] || continue
		family="$(basename "$dir")"
		for f in "$dir"*-0000[1-9]-of-*.gguf; do
			[ -e "$f" ] || continue
			base="$(basename "$f")"
			if [[ "$base" =~ ^(.*)-([0-9]{5})-of-([0-9]{5})\.gguf$ ]]; then
				prefix="${BASH_REMATCH[1]}"
				idx=$((10#${BASH_REMATCH[2]}))
				total=$((10#${BASH_REMATCH[3]}))
			else
				continue
			fi
			[ "$idx" -eq 1 ] || continue
			# Strata-internal artifacts that happen to be GGUF-shaped:
			case "$prefix" in trunk*|expert-profile*) continue ;; esac
			sum=0; i=1; ok=1
			while [ "$i" -le "$total" ]; do
				sfile="$(printf '%s%s-%05d-of-%05d.gguf' "$dir" "$prefix" "$i" "$total")"
				if [ ! -f "$sfile" ] || [ ! -f "$sfile.done" ] || ! is_gguf "$sfile"; then
					ok=0; break
				fi
				size=$(stat -f%z "$sfile")
				sum=$((sum + size))
				i=$((i + 1))
			done
			[ "$ok" -eq 1 ] || continue
			mp=0
			for m in "$dir"mmproj-*.gguf; do
				if [ -e "$m" ] && [ -f "$m.done" ] && is_gguf "$m"; then mp=1; break; fi
			done
			echo "ELIGIBLE|$family|$prefix|$total|$sum|$mp"
		done
	done
	return 0
}

list_models() {
	local out
	out="$(scan 2>&1)"
	case "$out" in
		ERR\|*) echo "${out#ERR|}"; return 1 ;;
	esac
	if [ -z "$out" ]; then
		echo "No eligible Strata models found."
		echo "(A model is eligible when its split GGUF set is complete and every shard has a .done marker.)"
		return 0
	fi
	echo "$out" | awk -F'|' '/^ELIGIBLE\|/ {
		printf "%s - %s (%s shards, %.1f GB%s)\n", $2, $3, $4, $5/1e9, ($6=="1" ? "; vision" : "")
	}'
}

resolve_family() { # [family-arg] -> prints family name, or ERR|... and returns 1
	local arg="${1:-}" fams sel n out
	out="$(scan 2>&1)"
	case "$out" in
		ERR\|*) echo "${out#ERR|}"; return 1 ;;
	esac
	fams="$(echo "$out" | awk -F'|' '/^ELIGIBLE\|/ {print $2}' | sort -u)"
	if [ -n "$arg" ]; then
		if echo "$fams" | grep -qx -- "$arg"; then echo "$arg"; return 0; fi
		echo "Unknown model family: $arg"; return 1
	fi
	sel="$(get_state selected)"
	if [ -n "$sel" ] && echo "$fams" | grep -qx -- "$sel"; then echo "$sel"; return 0; fi
	n="$(echo "$fams" | grep -c . || true)"
	if [ "$n" -eq 1 ]; then echo "$fams"; return 0; fi
	echo "Multiple Strata models found - use 'Choose active model' first."; return 1
}

do_link() { # family
	local family="$1" line dir prefix total mp i m src n=0
	line="$(scan | grep "^ELIGIBLE|$family|" | head -n 1)"
	if [ -z "$line" ]; then echo "No eligible model found in family: $family"; return 1; fi
	prefix="$(echo "$line" | cut -d'|' -f3)"
	total="$(echo "$line" | cut -d'|' -f4)"
	mp="$(echo "$line" | cut -d'|' -f6)"
	dir="$STRATA_MODELS/$family/"
	if ! mkdir -p "$BRIDGE_ROOT/$family"; then
		echo "Cannot create $BRIDGE_ROOT - check permissions."; return 1
	fi
	i=1
	while [ "$i" -le "$total" ]; do
		src="$(printf '%s%s-%05d-of-%05d.gguf' "$dir" "$prefix" "$i" "$total")"
		if ln -sf "$src" "$BRIDGE_ROOT/$family/$(basename "$src")"; then n=$((n + 1)); fi
		i=$((i + 1))
	done
	if [ "$mp" = "1" ]; then
		for m in "$dir"mmproj-*.gguf; do
			[ -e "$m" ] || continue
			[ -f "$m.done" ] || continue
			is_gguf "$m" || continue
			if ln -sf "$m" "$BRIDGE_ROOT/$family/$(basename "$m")"; then n=$((n + 1)); fi
		done
	fi
	set_state enabled 1
	set_state selected "$family"
	touch "$LMS_MODELS" 2>/dev/null || true
	echo "Bridge is ON."
	echo "Linked $n file(s) for \"$family\" into:"
	echo "  $BRIDGE_ROOT/$family"
	echo ""
	echo "Next steps:"
	echo "1. In LM Studio, refresh the model list (My Models) or restart LM Studio."
	echo "2. The model then appears in LM Studio and to Bionic over LM Link."
	echo ""
	echo "Note: the bridge controls visibility, not loading. Running the model in"
	echo "Strata and Bionic at the same time uses roughly double the RAM/GPU."
}

do_enable() {
	local out fam
	out="$(resolve_family "${1:-}")" || { echo "$out"; return 1; }
	fam="$out"
	do_link "$fam"
}

do_disable() {
	local removed=0 l tgt
	if [ -d "$BRIDGE_ROOT" ]; then
		while IFS= read -r l; do
			tgt="$(readlink "$l")"
			case "$tgt" in
				"$STRATA_MODELS"/*) rm -f "$l"; removed=$((removed + 1)) ;;
			esac
		done < <(find "$BRIDGE_ROOT" -type l 2>/dev/null)
		find "$BRIDGE_ROOT" -mindepth 1 -depth -type d -empty -delete 2>/dev/null || true
		rmdir "$BRIDGE_ROOT" 2>/dev/null || true
	fi
	set_state enabled 0
	echo "Bridge is OFF."
	echo "Removed $removed bridge symlink(s). Strata files were not touched."
}

do_select() { # family
	local fam="${1:-}"
	if [ -z "$fam" ]; then echo "Usage: select <family>"; return 1; fi
	if ! scan | grep -q "^ELIGIBLE|$fam|"; then
		echo "Unknown or ineligible model family: $fam"; return 1
	fi
	set_state selected "$fam"
	if [ "$(get_state enabled)" = "1" ]; then
		do_link "$fam"
	else
		echo "Active model set to: $fam"
		echo "(Bridge is OFF - enable it to link this model.)"
	fi
}

do_status() {
	local en sel
	en="$(get_state enabled)"; sel="$(get_state selected)"
	if [ "$en" = "1" ]; then echo "Bridge: ON"; else echo "Bridge: OFF"; fi
	echo "Active model: ${sel:-none selected}"
	if [ -d "$BRIDGE_ROOT" ]; then
		echo "Linked files:"
		find "$BRIDGE_ROOT" -type l 2>/dev/null | sed "s|^|  |"
	fi
	echo ""
	echo "Models available from Strata:"
	local out
	out="$(scan 2>&1)"
	case "$out" in
		ERR\|*) echo "  ${out#ERR|}"; return 0 ;;
	esac
	if [ -z "$out" ]; then
		echo "  (none found)"
	else
		echo "$out" | awk -F'|' '/^ELIGIBLE\|/ {
			printf "  %s - %s (%s shards, %.1f GB%s)\n", $2, $3, $4, $5/1e9, ($6=="1" ? "; vision" : "")
		}'
	fi
}

cmd="${1:-status}"
[ $# -gt 0 ] && shift
case "$cmd" in
	scan) scan ;;
	list) list_models ;;
	status) do_status ;;
	enable) do_enable "${1:-}" ;;
	disable) do_disable ;;
	select) do_select "${1:-}" ;;
	uninstall)
		do_disable > /dev/null
		rm -rf "$STATE_DIR"
		echo "Strata Bridge settings removed."
		;;
	*) echo "Unknown command: $cmd"; exit 1 ;;
esac