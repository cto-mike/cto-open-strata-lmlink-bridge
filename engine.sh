#!/bin/bash
# StrataBridge2.0 engine — links Strata GGUF models into LM Studio via symlinks
# so LM Studio indexes them and Bionic (Windows) can use them over LM Link.
#
# Safety: symlinks only. Files under ~/Documents/Strata are never copied,
# moved, or modified. Only symlinks whose target resolves under
# ~/Documents/Strata/Models are ever removed. This engine never touches the
# older StrataBridge (v1) paths except a read-only coexistence check.
#
# Usage: engine.sh <command> [args]
#   scan            raw eligible-model list (machine readable)
#   list            human-readable eligible-model list ("key - details")
#   status          bridge state + linked files + available models
#   enable [key]    link the chosen/selected model into LM Studio
#   disable         remove all bridge symlinks
#   select <key>    choose the active model (re-links if bridge is on)
#   resync          re-scan and, if bridge is on, re-link the selection
#   uninstall       disable + remove 2.0 namespace + remove 2.0 state
#
# Model keys are variant-aware: "<family>/<prefix>", e.g.
#   qwen4-35b-a3b/Qwen4-35B-A3B-UD-Q4_K_XL
# A bare family or bare prefix is accepted only when it resolves to exactly
# one eligible model.

set -u
US=$'\x1f'
export PATH=/usr/bin:/bin:/usr/sbin:/sbin:$PATH

STRATA_MODELS="$HOME/Documents/Strata/Models"
LMS_MODELS="$HOME/.lmstudio/models"
BRIDGE_ROOT="$LMS_MODELS/stratabridge2"
STATE_DIR="$HOME/Library/Application Support/StrataBridge2.0"
STATE_FILE="$STATE_DIR/state"
V1_BRIDGE_ROOT="$LMS_MODELS/strata-bridge"   # read-only coexistence check only

# Compat table: sanctioned shared-shard substitutions.
# When part <idx> of <total> is missing from set <family>/<prefix>, the set may
# be served by linking the same-numbered part from <supplier_family>/
# <supplier_prefix> UNDER THE MISSING SET'S FILENAME — but only if the supplier
# file's .done sha256 equals the recorded value. The recorded value was
# verified against the upstream Git-LFS object id on 2026-12-15 (both variants
# share one byte-identical per-layer-embedding table). Never add an entry
# without hash proof; compat links are always flagged (COMPAT) in list/status.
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

done_sha256() { # file (without .done)
	local d="$1.done" s
	[ -f "$d" ] || return 1
	s="$(sed -n 's/^sha256 \([0-9a-fA-F]\{64\}\).*/\1/p' "$d" | head -n 1)"
	[ -n "$s" ] || return 1
	echo "$s"
}

compat_entry() { # family prefix idx total -> "supplier_family|supplier_prefix|sha256"
	local e ef ep ei et sf sp sh
	for e in "${COMPAT_TABLE[@]}"; do
		IFS='|' read -r ef ep ei et sf sp sh <<< "$e"
		if [ "$ef" = "$1" ] && [ "$ep" = "$2" ] && [ "$ei" = "$3" ] && [ "$et" = "$4" ]; then
			echo "$sf|$sp|$sh"; return 0
		fi
	done
	return 1
}

compat_supplies() { # sel_family sel_prefix link_family target_basename
	local e ef ep ei et sf sp sh
	for e in "${COMPAT_TABLE[@]}"; do
		IFS='|' read -r ef ep ei et sf sp sh <<< "$e"
		if [ "$ef" = "$1" ] && [ "$ep" = "$2" ] && [ "$sf" = "$3" ]; then
			case "$4" in "$sp"-*) return 0 ;; esac
		fi
	done
	return 1
}

compat_part() { # "2:PrefixA,3:PrefixB" idx -> supplier prefix (or failure)
	local list="$1" idx="$2" c
	for c in ${list//,/ }; do
		if [ "${c%%:*}" = "$idx" ]; then echo "${c#*:}"; return 0; fi
	done
	return 1
}

v1_link_count() {
	find "$V1_BRIDGE_ROOT" -type l 2>/dev/null | wc -l | tr -d ' '
}

# ---- scan ---------------------------------------------------------------
# Prints eligible models. A family dir is eligible when it holds a COMPLETE
# split set (every part has a .gguf + matching .done sha256), OR when a
# COMPAT_TABLE entry covers the missing parts with hash-verified suppliers.
# Blocklisted artifacts (trunk*, expert-profile*, *.strata) are ignored.
# Output lines: family<TAB>prefix<TAB>parts<TAB>size<TAB>compat
scan() {
	local famdir family f base prefix total parts missing size compat
	[ -d "$STRATA_MODELS" ] || return 0
	for famdir in "$STRATA_MODELS"/*/; do
		[ -d "$famdir" ] || continue
		family="$(basename "$famdir")"
		# unique split-part prefixes in this family dir
		local prefixes="" pf
		for f in "$famdir"*.gguf; do
			[ -f "$f" ] || continue
			base="$(basename "$f" .gguf)"
			case "$base" in
				trunk*|expert-profile*) continue ;;
				*-[0-9][0-9][0-9][0-9][0-9]-of-[0-9][0-9][0-9][0-9][0-9]) ;;
				*) continue ;;
			esac
			pf="${base%-of-*}"; pf="${pf%-*}"
			case " $prefixes " in *" $pf "*) ;; *) prefixes="$prefixes $pf" ;; esac
		done
		for prefix in $prefixes; do
			# total parts from filename
			total=""
			for f in "$famdir$prefix"-[0-9][0-9][0-9][0-9][0-9]-of-[0-9][0-9][0-9][0-9][0-9].gguf; do
				[ -f "$f" ] || continue
				total="${f##*-of-}"; total="${total%.gguf}"; total=$((10#$total))
				break
			done
			[ -n "$total" ] || continue
			parts=""; missing=""
			local p n5 hit
			for p in $(seq 1 "$total"); do
				n5="$(printf '%05d' "$p")"
				hit="$famdir$prefix-$n5-of-$(printf '%05d' "$total").gguf"
				if [ ! -f "$hit" ]; then missing="$missing $p"; continue; fi
				if ! done_sha256 "$hit" >/dev/null 2>&1; then missing="$missing $p"; continue; fi
				parts="$parts $p"
			done
			compat=""
			if [ -n "$missing" ]; then
				local list="" mp ce sf sp sh sup
				for mp in $missing; do
					ce="$(compat_entry "$family" "$prefix" "$mp" "$total")" || { list=""; break; }
					IFS='|' read -r sf sp sh <<< "$ce"
					n5="$(printf '%05d' "$mp")"
					sup="$STRATA_MODELS/$sf/$sp-$n5-of-$(printf '%05d' "$total").gguf"
					[ -f "$sup" ] || { list=""; break; }
					local got; got="$(done_sha256 "$sup")" || { list=""; break; }
					[ "$got" = "$sh" ] || { list=""; break; }
					list="$list $mp:$sp"
				done
				[ -n "$list" ] && compat="${list# }"
			fi
			[ -n "$missing" ] && [ -z "$compat" ] && continue  # incomplete, no compat -> not eligible
			size=0
			for f in "$famdir$prefix"-[0-9][0-9][0-9][0-9][0-9]-of-[0-9][0-9][0-9][0-9][0-9].gguf; do
				[ -f "$f" ] || continue
				local k; k="$(du -k "$f" 2>/dev/null | awk '{print $1}')"
				size=$(( size + ${k:-0} ))
			done
			printf '%s\x1f%s\x1f%s\x1f%s\x1f%s\x1f%s\n' "$family" "$prefix" "$total" "$parts" "$size" "$compat"
		done
	done
}

# ---- list ---------------------------------------------------------------
list_models() {
	local fam prefix total parts size compat gb
	while IFS="$US" read -r fam prefix total parts size compat; do
		gb=$(( size / 1024 / 1024 ))
		if [ -n "$compat" ]; then
			echo "$fam/$prefix - ${gb}GiB, ${total} parts (COMPAT: missing part(s) served from verified supplier)"
		else
			echo "$fam/$prefix - ${gb}GiB, ${total} parts"
		fi
	done < <(scan)
}

# resolve_key <user-key> -> "family prefix" (fails on unknown/ambiguous)
resolve_key() {
	local key="$1" fam prefix hits
	key="${key%/}"
	[ -n "$key" ] || return 1
	# exact family/prefix
	if [[ "$key" == */* ]]; then
		fam="${key%%/*}"; prefix="${key#*/}"
		if scan | awk -F"$US" -v f="$fam" -v p="$prefix" '$1==f && $2==p {found=1} END{exit !found}'; then
			echo "$fam $prefix"; return 0
		fi
		return 1
	fi
	# bare prefix: unique match
	hits="$(scan | awk -F"$US" -v p="$key" '$2==p {print $1"/"$2}')"
	if [ "$(printf '%s\n' "$hits" | grep -c .)" = "1" ]; then echo "$hits"; return 0; fi
	# bare family: unique match
	hits="$(scan | awk -F"$US" -v f="$key" '$1==f {print $1"/"$2}')"
	if [ "$(printf '%s\n' "$hits" | grep -c .)" = "1" ]; then echo "$hits"; return 0; fi
	if [ -n "$hits" ]; then
		echo "AMBIGUOUS: '$key' matches multiple models:" >&2
		printf '%s\n' "$hits" | sed 's/^/  /' >&2
		return 2
	fi
	return 1
}

# ---- clear / link --------------------------------------------------------
# Remove ONLY symlinks under BRIDGE_ROOT whose resolved target is under
# STRATA_MODELS. Never touches real files or v1 paths.
clear_links() {
	local l tgt
	[ -d "$BRIDGE_ROOT" ] || return 0
	while IFS= read -r l; do
		[ -L "$l" ] || continue
		tgt="$(cd "$(dirname "$l")" && cd "$(dirname "$(readlink "$l")")" 2>/dev/null && pwd)/$(basename "$(readlink "$l")")"
		case "$tgt" in "$STRATA_MODELS"/*) rm -f "$l" ;; esac
	done < <(find "$BRIDGE_ROOT" -type l 2>/dev/null)
	# prune empty dirs under BRIDGE_ROOT
	find "$BRIDGE_ROOT" -mindepth 1 -type d -empty -delete 2>/dev/null || true
}

do_link() { # family prefix compat
	local fam="$1" prefix="$2" compat="${3:-}"
	local src="$STRATA_MODELS/$fam" dst="$BRIDGE_ROOT/$fam/$prefix"
	[ -d "$src" ] || { echo "ERROR: source missing: $src" >&2; return 1; }
	clear_links
	mkdir -p "$dst"
	local f base n5 total5=""
	for f in "$src/$prefix"-[0-9][0-9][0-9][0-9][0-9]-of-[0-9][0-9][0-9][0-9][0-9].gguf; do
		[ -f "$f" ] || continue
		base="$(basename "$f")"
		total5="${base##*-of-}"; total5="${total5%.gguf}"
		ln -sfn "$f" "$dst/$base" || { echo "ERROR: link failed: $dst/$base" >&2; return 1; }
	done
	if [ -n "$compat" ]; then
		local c mp sp sup
		for c in ${compat//,/ }; do
			mp="${c%%:*}"; sp="${c#*:}"
			n5="$(printf '%05d' "$mp")"
			sup="$src/$sp-$n5-of-$total5.gguf"
			[ -f "$sup" ] || { echo "ERROR: compat supplier missing: $sup" >&2; return 1; }
			ln -sfn "$sup" "$dst/$prefix-$n5-of-$total5.gguf" || { echo "ERROR: compat link failed: $dst/$prefix-$n5-of-$total5.gguf" >&2; return 1; }
		done
	fi
	if [ -f "$src/mmproj-BF16.gguf" ]; then
		ln -sfn "$src/mmproj-BF16.gguf" "$dst/mmproj-BF16.gguf" || { echo "ERROR: link failed: $dst/mmproj-BF16.gguf" >&2; return 1; }
	fi
	echo "Linked $fam/$prefix -> $dst"
	if v1_link_count | grep -qv '^0$'; then
		echo "Warning: older StrataBridge (v1) also has $(v1_link_count) symlink(s) in $V1_BRIDGE_ROOT."
		echo "Both bridges are active; Bionic will see duplicate models. 2.0 does not modify v1."
	fi
	return 0
}

do_enable() { # [key]
	local key="${1:-}" fam prefix compat
	if [ -z "$key" ]; then
		key="$(get_state selected)"
		if [ -z "$key" ]; then
			local first; first="$(scan | head -n 1)"
			[ -n "$first" ] || { echo "ERROR: no eligible models found under $STRATA_MODELS" >&2; return 1; }
			IFS="$US" read -r fam prefix _ _ _ compat <<< "$first"
			key="$fam/$prefix"
		fi
	fi
	local resolved; resolved="$(resolve_key "$key")" || { echo "ERROR: unknown model key: $key" >&2; return 1; }
	IFS=' ' read -r fam prefix <<< "$resolved"
	compat="$(scan | awk -F"$US" -v f="$fam" -v p="$prefix" '$1==f && $2==p {print $NF}')"
	do_link "$fam" "$prefix" "$compat" || return 1
	set_state enabled 1
	set_state selected "$fam/$prefix"
	echo "StrataBridge2.0 ENABLED with $fam/$prefix"
}

do_disable() {
	clear_links
	set_state enabled 0
	echo "StrataBridge2.0 DISABLED (all 2.0 symlinks removed)."
}

do_select() { # <key>
	local key="${1:-}"
	[ -n "$key" ] || { echo "Usage: engine.sh select <family/prefix>" >&2; return 1; }
	local resolved; resolved="$(resolve_key "$key")" || return 1
	IFS=' ' read -r fam prefix <<< "$resolved"
	set_state selected "$fam/$prefix"
	if [ "$(get_state enabled)" = "1" ]; then
		local compat; compat="$(scan | awk -F"$US" -v f="$fam" -v p="$prefix" '$1==f && $2==p {print $NF}')"
		do_link "$fam" "$prefix" "$compat" || return 1
		echo "Selected and linked $fam/$prefix"
	else
		echo "Selected $fam/$prefix (bridge is off; it will link on enable/resync)"
	fi
}

# ---- resync ---------------------------------------------------------------
do_resync() {
	local key; key="$(get_state selected)"
	if [ -z "$key" ]; then echo "ERROR: no model selected; run: engine.sh select <family/prefix>" >&2; return 1; fi
	local resolved; resolved="$(resolve_key "$key")" || { echo "ERROR: selected model no longer eligible: $key" >&2; return 1; }
	if [ "$(get_state enabled)" = "1" ]; then
		IFS=' ' read -r fam prefix <<< "$resolved"
		local compat; compat="$(scan | awk -F"$US" -v f="$fam" -v p="$prefix" '$1==f && $2==p {print $NF}')"
		do_link "$fam" "$prefix" "$compat" || return 1
		echo "Resynced: $fam/$prefix"
	else
		echo "Bridge is off; selection recorded: $key"
	fi
}

# ---- status ---------------------------------------------------------------
do_status() {
	local enabled; enabled="$(get_state enabled)"
	local selected; selected="$(get_state selected)"
	echo "StrataBridge2.0"
	echo "  enabled:  ${enabled:-0}"
	echo "  selected: ${selected:-none}"
	echo "  namespace: $BRIDGE_ROOT"
	local n=0 l
	while IFS= read -r l; do n=$((n+1)); echo "  link: $l"; done < <(find "$BRIDGE_ROOT" -type l 2>/dev/null)
	[ "$n" = 0 ] && echo "  links: none"
	if v1_link_count | grep -qv '^0$'; then
		echo "  note: older StrataBridge (v1) has $(v1_link_count) symlink(s) active in $V1_BRIDGE_ROOT."
		echo "        Both bridges active -> duplicate models in Bionic. 2.0 never modifies v1."
	fi
	echo "  available models:"
	local fam prefix total parts size compat
	while IFS="$US" read -r fam prefix total parts size compat; do
		if [ "$fam/$prefix" = "$selected" ]; then
			echo "    * $fam/$prefix (${total} parts)$( [ -n "$compat" ] && echo ' [COMPAT]' )"
		else
			echo "      $fam/$prefix (${total} parts)$( [ -n "$compat" ] && echo ' [COMPAT]' )"
		fi
	done < <(scan)
}

# ---- uninstall -------------------------------------------------------------
# Removes ONLY 2.0 artifacts: namespace + state dir. Never touches v1 paths
# or any Strata files. Verifies Strata model file count is unchanged.
do_uninstall() {
	local before after
	before="$(find "$STRATA_MODELS" -type f 2>/dev/null | wc -l | tr -d ' ')"
	do_disable > /dev/null 2>&1 || true
	rm -rf "$BRIDGE_ROOT"
	rm -rf "$STATE_DIR"
	after="$(find "$STRATA_MODELS" -type f 2>/dev/null | wc -l | tr -d ' ')"
	echo "StrataBridge2.0 uninstalled."
	echo "  removed: $BRIDGE_ROOT"
	echo "  removed: $STATE_DIR"
	if [ "$before" = "$after" ]; then
		echo "  verified: Strata files untouched ($before files under $STRATA_MODELS)."
	else
		echo "  WARNING: Strata file count changed ($before -> $after); investigate."
	fi
	echo "  the older StrataBridge (v1) was NOT touched."
}

# ---- dispatch ---------------------------------------------------------------
cmd="${1:-}"
case "$cmd" in
	scan) scan ;;
	list) list_models ;;
	status) do_status ;;
	enable) do_enable "${2:-}" ;;
	disable) do_disable ;;
	select) do_select "${2:-}" ;;
	resync) do_resync ;;
	uninstall) do_uninstall ;;
	*) echo "Usage: engine.sh <scan|list|status|enable [key]|disable|select <key>|resync|uninstall>" >&2; exit 1 ;;
esac
