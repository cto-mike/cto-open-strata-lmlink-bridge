#!/bin/bash
# Strata Bridge engine
# Links Strata-installed GGUF models into LM Studio's model library via
# symlinks, so LM Studio indexes them and Bionic can use them over LM Link.
#
# Safety: symlinks only. Model files are never copied, moved, or modified.
# Only symlinks that point inside ~/Documents/Strata/Models are ever removed.
#
# Usage: engine.sh <command> [args]
#   scan                 raw eligible-model list (machine readable)
#   list                 human-readable eligible-model list ("key - details")
#   status               bridge state + linked files + available models
#   enable [key]         link the chosen/selected model into LM Studio
#   disable              remove all bridge symlinks
#   select <key>         choose the active model (re-links if bridge is on)
#   resync               re-scan and, if the bridge is on, re-link the selection
#   uninstall            disable + delete all Strata Bridge settings
#
# Model keys are variant-aware: "<family>/<prefix>", e.g.
#   qwen4-35b-a3b/Qwen4-35B-A3B-UD-IQ3_XXS
# A bare family or bare prefix is accepted only when it resolves to exactly
# one eligible model. Legacy family-only state values still resolve when the
# family has exactly one eligible variant.

set -u
export PATH=/usr/bin:/bin:/usr/sbin:/sbin:$PATH

STRATA_MODELS="$HOME/Documents/Strata/Models"
LMS_MODELS="$HOME/.lmstudio/models"
BRIDGE_ROOT="$LMS_MODELS/strata-bridge"
STATE_DIR="$HOME/Library/Application Support/StrataBridge"
STATE_FILE="$STATE_DIR/state"

# Compat table: sanctioned shared-shard substitutions.
#
# When part <idx> of <total> is missing from set <family>/<prefix>, the set may
# still be served by linking the same-numbered part from <supplier_family>/
# <supplier_prefix> UNDER THE MISSING SET'S FILENAME — but only if the supplier
# file's .done sha256 equals the recorded value below. The recorded value was
# verified against the upstream Git-LFS object id on 2026-12-15 (both variants
# share one byte-identical per-layer-embedding table; see debugging-steps.md
# Phase 0/1). Never add an entry without that hash proof, and compat links are
# always flagged (COMPAT) in list/status — nothing is silently faked.
#
# Format: family|prefix|idx|total|supplier_family|supplier_prefix|sha256
COMPAT_TABLE=(
	"qwen4-35b-a3b|Qwen4-35B-A3B-UD-IQ3_XXS|2|2|qwen4-35b-a3b|Qwen4-35B-A3B-UD-Q4_K_XL|419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4"
)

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

# done_sha256: prints the sha256 recorded in a shard's .done marker
done_sha256() { # file (without .done)
	local d="$1.done" s
	[ -f "$d" ] || return 1
	s="$(sed -n 's/^sha256 \([0-9a-fA-F]\{64\}\).*/\1/p' "$d" | head -n 1)"
	[ -n "$s" ] || return 1
	echo "$s"
}

# compat_entry: family prefix idx total -> "supplier_family|supplier_prefix|sha256"
compat_entry() {
	local e ef ep ei et sf sp sh
	for e in "${COMPAT_TABLE[@]}"; do
		IFS='|' read -r ef ep ei et sf sp sh <<< "$e"
		if [ "$ef" = "$1" ] && [ "$ep" = "$2" ] && [ "$ei" = "$3" ] && [ "$et" = "$4" ]; then
			echo "$sf|$sp|$sh"
			return 0
		fi
	done
	return 1
}

# compat_supplies: family prefix link_family target_basename
# -> success if a compat entry sanctions target_basename for the selection
compat_supplies() {
	local e ef ep ei et sf sp sh
	for e in "${COMPAT_TABLE[@]}"; do
		IFS='|' read -r ef ep ei et sf sp sh <<< "$e"
		if [ "$ef" = "$1" ] && [ "$ep" = "$2" ] && [ "$sf" = "$3" ]; then
			case "$4" in "$sp"-*) return 0 ;; esac
		fi
	done
	return 1
}

# compat_part: "2:PrefixA,3:PrefixB" idx -> supplier prefix (or failure)
compat_part() {
	local list="$1" idx="$2" c
	for c in ${list//,/ }; do
		if [ "${c%%:*}" = "$idx" ]; then echo "${c#*:}"; return 0; fi
	done
	return 1
}

# scan: one line per eligible model:
#   ELIGIBLE|family|prefix|shards|bytes|has_mmproj|compat
# compat is empty, or a comma-separated "idx:supplier_prefix" list for parts
# served from another set via the verified compat table.
# Eligible = every shard present natively (file + .done + GGUF magic), or each
# missing shard covered by a compat entry whose supplier verifies by sha256.
# Strata-internal artifacts (trunk*, expert-profile*) stay blocklisted.
scan() {
	if [ ! -d "$STRATA_MODELS" ]; then
		echo "ERR|Strata models folder not found: $STRATA_MODELS"
		return 1
	fi
	local dir f base prefix idx total i sfile size sum mp family ok m cpart ce sfamily sprefix expsha spfile spsha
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
			sum=0; ok=1; cpart=""
			i=1
			while [ "$i" -le "$total" ]; do
				sfile="$(printf '%s%s-%05d-of-%05d.gguf' "$dir" "$prefix" "$i" "$total")"
				if [ -f "$sfile" ] && [ -f "$sfile.done" ] && is_gguf "$sfile"; then
					size=$(stat -f%z "$sfile")
					sum=$((sum + size))
					i=$((i + 1))
					continue
				fi
				# Native shard missing -> try the verified compat table.
				if ce="$(compat_entry "$family" "$prefix" "$i" "$total")"; then
					IFS='|' read -r sfamily sprefix expsha <<< "$ce"
					spfile="$(printf '%s%s-%05d-of-%05d.gguf' "$STRATA_MODELS/$sfamily/" "$sprefix" "$i" "$total")"
					if [ -f "$spfile" ] && [ -f "$spfile.done" ] && is_gguf "$spfile"; then
						spsha="$(done_sha256 "$spfile")"
						if [ "$spsha" = "$expsha" ]; then
							size=$(stat -f%z "$spfile")
							sum=$((sum + size))
							cpart="${cpart:+$cpart,}$i:$sprefix"
							i=$((i + 1))
							continue
						fi
					fi
				fi
				ok=0; break
			done
			[ "$ok" -eq 1 ] || continue
			mp=0
			for m in "$dir"mmproj-*.gguf; do
				if [ -e "$m" ] && [ -f "$m.done" ] && is_gguf "$m"; then mp=1; break; fi
			done
			echo "ELIGIBLE|$family|$prefix|$total|$sum|$mp|$cpart"
		done
	done
	return 0
}

# format_models: [indent] — reads scan lines on stdin, prints "key - details".
# The model key comes FIRST so the UI can recover it by splitting on the first
# " - " (keys never contain spaces).
format_models() {
	awk -F'|' -v ind="${1:-}" '/^ELIGIBLE\|/ {
		key = $2 "/" $3
		details = sprintf("%s shards, %.1f GB", $4, $5 / 1e9)
		if ($6 == "1") details = details "; vision"
		if ($7 != "") {
			n = split($7, parts, ",")
			cstr = ""
			for (j = 1; j <= n; j++) {
				split(parts[j], pp, ":")
				cstr = cstr (j > 1 ? ", " : "") "part " pp[1] " from " pp[2]
			}
			details = details "; COMPAT: " cstr
		}
		printf "%s%s - %s\n", ind, key, details
	}'
}

list_models() {
	local out
	out="$(scan 2>&1)"
	case "$out" in
		ERR\|*) echo "${out#ERR|}"; return 1 ;;
	esac
	if [ -z "$out" ]; then
		echo "No eligible Strata models found."
		echo "(A model is eligible when its split GGUF set is complete — or every"
		echo "missing part is covered by a sha256-verified compat entry — and each"
		echo "native shard has a .done marker.)"
		return 0
	fi
	echo "$out" | format_models
}

# resolve_key: [arg] -> prints "family/prefix", or an error message + exit 1
resolve_key() {
	local arg="${1:-}" out all sel match n
	out="$(scan 2>&1)"
	case "$out" in
		ERR\|*) echo "${out#ERR|}"; return 1 ;;
	esac
	if [ -z "$out" ]; then
		echo "No eligible Strata models found."
		return 1
	fi
	all="$(echo "$out" | awk -F'|' '/^ELIGIBLE\|/ {print $2 "/" $3}')"
	if [ -n "$arg" ]; then
		case "$arg" in
			*/*)
				if echo "$all" | grep -qx -- "$arg"; then echo "$arg"; return 0; fi
				echo "Unknown model: $arg"; return 1 ;;
			*)
				# Bare family or bare prefix: accept only if unambiguous.
				match="$(echo "$all" | awk -F'/' -v a="$arg" '$1 == a || $2 == a')"
				n="$(echo "$match" | grep -c . )"
				if [ "$n" -eq 1 ]; then echo "$match"; return 0; fi
				if [ "$n" -gt 1 ]; then
					echo "Ambiguous model \"$arg\" — matches:"; echo "$match" | sed 's/^/  /'
					return 1
				fi
				echo "Unknown model: $arg"; return 1 ;;
		esac
	fi
	sel="$(get_state selected)"
	if [ -n "$sel" ]; then
		case "$sel" in
			*/*)
				if echo "$all" | grep -qx -- "$sel"; then echo "$sel"; return 0; fi
				# stale key -> fall through
				;;
			*)
				# legacy family-only state: OK if the family has one variant
				match="$(echo "$all" | awk -F'/' -v a="$sel" '$1 == a')"
				if [ "$(echo "$match" | grep -c .)" -eq 1 ]; then echo "$match"; return 0; fi
				;;
		esac
	fi
	n="$(echo "$all" | grep -c .)"
	if [ "$n" -eq 1 ]; then echo "$all"; return 0; fi
	echo "Multiple Strata models found — use 'Choose active model' first:"
	echo "$all" | sed 's/^/  /'
	return 1
}

# clear_links: remove symlinks in one family's bridge folder, using the same
# safety rule as disable: only symlinks whose target is under Strata's Models
# folder. Prevents stale variant files mixing with the new selection.
clear_links() { # family
	local family="$1" l tgt
	[ -d "$BRIDGE_ROOT/$family" ] || return 0
	while IFS= read -r l; do
		[ -L "$l" ] || continue
		tgt="$(readlink "$l")"
		case "$tgt" in
			"$STRATA_MODELS"/*) rm -f "$l" ;;
		esac
	done < <(find "$BRIDGE_ROOT/$family" -type l 2>/dev/null)
	return 0
}

do_link() { # family/prefix key
	local key="$1" family prefix line dir total mp compat i sp src linkname n=0
	family="${key%%/*}"; prefix="${key#*/}"
	line="$(scan | awk -F'|' -v f="$family" -v p="$prefix" '$1 == "ELIGIBLE" && $2 == f && $3 == p')"
	if [ -z "$line" ]; then echo "No eligible model found: $key"; return 1; fi
	total="$(echo "$line" | cut -d'|' -f4)"
	mp="$(echo "$line" | cut -d'|' -f6)"
	compat="$(echo "$line" | cut -d'|' -f7)"
	dir="$STRATA_MODELS/$family/"
	if ! mkdir -p "$BRIDGE_ROOT/$family"; then
		echo "Cannot create $BRIDGE_ROOT - check permissions."; return 1
	fi
	clear_links "$family"
	i=1
	while [ "$i" -le "$total" ]; do
		linkname="$(printf '%s-%05d-of-%05d.gguf' "$prefix" "$i" "$total")"
		if sp="$(compat_part "$compat" "$i")"; then
			# Compat substitution: link the supplier's file under our name.
			src="$(printf '%s%s-%05d-of-%05d.gguf' "$dir" "$sp" "$i" "$total")"
		else
			src="$(printf '%s%s' "$dir" "$linkname")"
		fi
		if ln -sf "$src" "$BRIDGE_ROOT/$family/$linkname"; then n=$((n + 1)); fi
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
	set_state selected "$key"
	touch "$LMS_MODELS" 2>/dev/null || true
	echo "Bridge is ON."
	echo "Linked $n file(s) for \"$key\" into:"
	echo "  $BRIDGE_ROOT/$family"
	if [ -n "$compat" ]; then
		echo "(compat substitution active: $compat — visible in list/status)"
	fi
	echo ""
	echo "Next steps:"
	echo "1. LM Studio re-indexes automatically within a few minutes (a manual"
	echo "   refresh of My Models also works)."
	echo "2. The model then appears in LM Studio and to Bionic over LM Link."
	echo ""
	echo "Note: the bridge controls visibility, not loading. Running the model in"
	echo "Strata and Bionic at the same time uses roughly double the RAM/GPU."
}

do_enable() {
	local out key
	out="$(resolve_key "${1:-}")" || { echo "$out"; return 1; }
	key="$out"
	do_link "$key"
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

do_select() { # family/prefix
	local key="${1:-}"
	if [ -z "$key" ]; then echo "Usage: select <family/prefix>"; return 1; fi
	key="$(resolve_key "$key")" || { echo "$key"; return 1; }
	set_state selected "$key"
	if [ "$(get_state enabled)" = "1" ]; then
		do_link "$key"
	else
		echo "Active model set to: $key"
		echo "(Bridge is OFF - enable it to link this model.)"
	fi
}

do_resync() {
	local key
	scan > /dev/null 2>&1 || { echo "Scan failed - is the Strata models folder present?"; return 1; }
	if [ "$(get_state enabled)" = "1" ]; then
		key="$(resolve_key)" || { echo "$key"; return 1; }
		do_link "$key"
	else
		echo "Bridge is OFF - nothing to re-link."
		echo ""
		echo "Eligible models:"
		list_models
	fi
}

do_status() {
	local en sel l rel lfam tgt tbase note sel_fam sel_prefix
	en="$(get_state enabled)"; sel="$(get_state selected)"
	if [ "$en" = "1" ]; then echo "Bridge: ON"; else echo "Bridge: OFF"; fi
	echo "Active model: ${sel:-none selected}"
	sel_fam=""; sel_prefix=""
	case "$sel" in
		*/*) sel_fam="${sel%%/*}"; sel_prefix="${sel#*/}" ;;
		*)   sel_fam="$sel" ;;
	esac
	if [ -d "$BRIDGE_ROOT" ]; then
		echo "Linked files:"
		while IFS= read -r l; do
			rel="${l#$BRIDGE_ROOT/}"
			lfam="${rel%%/*}"
			tgt="$(readlink "$l")"
			tbase="$(basename "$tgt")"
			note=""
			if [ ! -e "$l" ]; then
				note="MISSING TARGET"
			elif [ -n "$sel_prefix" ] && [ "$lfam" = "$sel_fam" ]; then
				case "$tbase" in
					mmproj-*.gguf|"$sel_prefix"-*.gguf) ;;
					*)
						# A verified compat supplier may legitimately differ.
						if ! compat_supplies "$sel_fam" "$sel_prefix" "$lfam" "$tbase"; then
							note="NOT FROM SELECTED MODEL"
						fi
						;;
				esac
			fi
			if [ -n "$note" ]; then
				echo "  $rel -> $tgt  [$note]"
			else
				echo "  $rel -> $tgt"
			fi
		done < <(find "$BRIDGE_ROOT" -type l 2>/dev/null)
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
		echo "$out" | format_models "  "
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
	resync) do_resync ;;
	uninstall)
		do_disable > /dev/null
		rm -rf "$STATE_DIR"
		echo "Strata Bridge settings removed."
		;;
	*) echo "Unknown command: $cmd"; exit 1 ;;
esac