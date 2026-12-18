#!/bin/bash
# Strata Bridge engine
# Links Strata-installed GGUF models into LM Studio's model library via
# symlinks, so LM Studio indexes them and Bionic can use them over LM Link.
#
# Safety: symlinks only. Model files are never copied, moved, or modified.
# Only symlinks that point inside ~/Documents/Strata/Models are ever removed.
#
# Usage: engine.sh <command> [args]
#
# Engine mode (recommended — the Windows-style architecture: Strata IS the
# inference engine; a bridge backend registered in LM Studio forwards requests
# to the running Strata server. ~+69% tok/s vs the symlink proxy on this box,
# 2026-12-18 A/B test; see ~/Documents/Strata/Workspace/upgrade.md):
#   engine-status        backend installed? runtime selected? is Strata serving?
#   engine-list          Strata run configs found on this machine (+ serving state)
#   engine-enable [model] [url]
#                        install the bridge backend, register the model as a
#                        placeholder entry, select the Strata runtime
#   engine-start [model] start a headless Strata server for the model (background)
#   engine-resync        re-register entries from the run configs; drop stale ones
#   engine-disable       unload + hand the GGUF engine selection back to llama.cpp
#   engine-uninstall     remove the bridge backend and its entries completely
#
# Legacy proxy mode (symlinks; LM Studio's own llama.cpp serves the weights):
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

HERE="$(cd "$(dirname "$0")" && pwd)"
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

# --------------------------------------------------------------------------------------------- engine mode
# The Windows-style architecture: Strata is the inference engine. A bridge backend
# registered in LM Studio (installed from the bridge/ package bundled next to this
# script, or the repo checkout when running from source) forwards LM Studio's
# requests to the running Strata server. Everything here is additive: it never
# touches the legacy symlink mode above, model files, or Strata's own app state.

STRATA_INSTALL="$HOME/.local/share/strata/install"
STRATA_CONTROL="/Applications/Strata.app/Contents/Resources/control"
LMS_HOME="${LMS_LMSTUDIO_HOME:-$HOME/.lmstudio}"
LMS_BIN="$LMS_HOME/bin/lms"
BACKEND_FAMILY="strata-macos-arm64"

# find_py: the interpreter the bridge runs with — Strata's bundled python first
# (the repo needs >= 3.10; the system python3 on old macOS is too old), else PATH.
find_py() {
	local c="$STRATA_CONTROL/python/bin/python3.12"
	if [ -x "$c" ]; then echo "$c"; return 0; fi
	if command -v python3 >/dev/null 2>&1; then command -v python3; return 0; fi
	echo "ERR|no Python 3.10+ interpreter found (looked for $c and python3)"
	return 1
}

# bridge_parent: the folder that CONTAINS the bridge/ package — the app bundle's
# Resources folder when built, the repo root when running from a checkout.
bridge_parent() {
	local d
	for d in "$HERE" "$HERE/../.."; do
		if [ -d "$d/bridge" ]; then (cd "$d" && pwd); return 0; fi
	done
	echo "ERR|the bridge/ package was not found next to engine.sh (rebuild the app with build.sh)"
	return 1
}

# cfg_json: one line per Strata run config, newest first:
#   model_name|port|max_context|has_api_key|config_path
cfg_json() {
	"$PY" - "$STRATA_INSTALL" <<'EOF'
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
if not d.is_dir():
    sys.exit(0)
files = [f for f in d.glob("strata-*.json") if f.is_file()]
for f in sorted(files, key=lambda p: (p.stat().st_mtime, p.name), reverse=True):
    try:
        c = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        continue
    if not c.get("model_name"):
        continue
    a = c.get("args", [])
    ctx = a[a.index("--max-context") + 1] if "--max-context" in a else ""
    print("%s|%s|%s|%s|%s" % (c["model_name"], int(c.get("port") or 8080), ctx,
                              "1" if c.get("api_key") else "0", f))
EOF
}

# resolve_cfg [arg]: pick a run config — exact model name, else substring, else
# the newest one when there is exactly one. Prints its cfg_json line or fails.
resolve_cfg() {
	local arg="${1:-}" all line
	all="$(cfg_json)"
	if [ -z "$all" ]; then
		echo "No Strata run configs found in $STRATA_INSTALL."
		echo "(Serve or install a model in Strata first — it writes strata-<model>.json there.)"
		return 1
	fi
	if [ -n "$arg" ]; then
		line="$(echo "$all" | awk -F'|' -v a="$arg" '$1 == a')"
		[ -z "$line" ] && line="$(echo "$all" | awk -F'|' -v a="$arg" 'index($1, a) > 0')"
		if [ -z "$line" ]; then
			echo "Unknown Strata model: $arg. Configs on this machine:"
			echo "$all" | cut -d'|' -f1 | sed 's/^/  /'
			return 1
		fi
	else
		line="$(echo "$all" | head -1)"
		if [ "$(echo "$all" | grep -c .)" -gt 1 ]; then
			echo "Several Strata configs found — name one explicitly:"
			echo "$all" | cut -d'|' -f1 | sed 's/^/  /'
			return 1
		fi
	fi
	echo "$line"
}

# serve_model url: the model name a server at url reports when loaded, else empty.
serve_model() {
	curl -sS -m 3 "$1/health" 2>/dev/null | "$PY" -c '
import json, sys
try:
    h = json.load(sys.stdin)
except Exception:
    sys.exit(0)
print(h.get("model", "") if isinstance(h, dict) and h.get("loaded") else "")' 2>/dev/null
}

backend_dir() {
	local d
	d="$(ls -d "$LMS_HOME/extensions/backends/$BACKEND_FAMILY-"* 2>/dev/null | tail -1)"
	if [ -n "$d" ] && [ -d "$d" ]; then echo "$d"; fi
}

# models_root: LM Studio's model store (its settings.json downloadsFolder, else default).
models_root() {
	"$PY" - "$LMS_HOME" <<'EOF'
import json, sys
from pathlib import Path
home = Path(sys.argv[1])
try:
    s = json.loads((home / "settings.json").read_text(encoding="utf-8-sig"))
except (OSError, ValueError):
    s = {}
d = s.get("downloadsFolder")
print(d if d and Path(d).is_dir() else home / "models")
EOF
}

# selected_engine: the GGUF engine LM Studio has selected, as a backend folder
# name. LM Studio 0.4.x keeps this in backend-preferences-v2.json
# (formatDefaults + versions); older builds used the v1 list — try both.
selected_engine() {
	"$PY" - "$LMS_HOME" <<'EOF'
import json, sys
from pathlib import Path
home = Path(sys.argv[1]) / ".internal"
try:
    v2 = json.loads((home / "backend-preferences-v2.json").read_text())
    name = v2.get("formatDefaults", {}).get("gguf")
    if name:
        print("%s-%s" % (name, v2.get("versions", {}).get(name, "")))
        sys.exit(0)
except (OSError, ValueError):
    pass
try:
    prefs = json.loads((home / "backend-preferences-v1.json").read_text())
except (OSError, ValueError):
    sys.exit(0)
for p in prefs:
    if isinstance(p, dict) and p.get("model_format") == "gguf":
        print("%s-%s" % (p.get("name", ""), p.get("version", "")))
        break
EOF
}

# bridge_entries: "name|url" per registered model in the installed bridge.json.
bridge_entries() {
	local bd; bd="$(backend_dir)"
	[ -n "$bd" ] && [ -f "$bd/bridge.json" ] || return 0
	"$PY" - "$bd/bridge.json" <<'EOF'
import json, sys
try:
    c = json.load(open(sys.argv[1], encoding="utf-8-sig"))
except (OSError, ValueError):
    sys.exit(0)
for m in c.get("models", []):
    if isinstance(m, dict):
        print("%s|%s" % (m.get("name", ""), m.get("url", "")))
EOF
}

cmd_engine_list() {
	local out name port ctx key path det served
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	out="$(cfg_json)"
	if [ -z "$out" ]; then
		echo "No Strata run configs found in $STRATA_INSTALL."
		echo "(Serve or install a model in Strata first — it writes strata-<model>.json there.)"
		return 0
	fi
	while IFS='|' read -r name port ctx key path eurl; do
		served="$(serve_model "http://127.0.0.1:$port")"
		# The desktop app may serve this model on another port: also check the
		# url the bridge entry is registered with.
		if [ -z "$served" ]; then
			eurl="$(bridge_entries | awk -F'|' -v n="$name" '$1 == n {print $2}')"
			[ -n "$eurl" ] && served="$(serve_model "$eurl")"
		fi
		det="port $port"
		[ -n "$ctx" ] && det="$det; ctx $ctx"
		[ "$key" = "1" ] && det="$det; api key set"
		if [ -n "$served" ]; then
			det="$det; SERVING ($served)"
		else
			det="$det; not running - start it with: engine.sh engine-start $name"
		fi
		printf '%s - %s\n' "$name" "$det"
	done <<< "$out"
}

cmd_engine_status() {
	local bd sel name url served legacy_state
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	bd="$(backend_dir)"
	echo "Strata Bridge — engine mode (Strata is the inference engine)"
	echo ""
	if [ -n "$bd" ]; then
		echo "Bridge backend:   installed ($(basename "$bd"))"
	else
		echo "Bridge backend:   NOT installed - run: engine.sh engine-enable"
	fi
	sel="$(selected_engine)"
	case "$sel" in
		"$BACKEND_FAMILY-"*) echo "GGUF engine:       $sel  (Strata bridge - correct)" ;;
		"") echo "GGUF engine:       none selected" ;;
		*) echo "GGUF engine:       $sel"
		   echo "                    ^ NOT the Strata bridge: LM Studio would load bridge entries with"
		   echo "                      llama.cpp and fail. Fix: engine.sh engine-enable (or:"
		   echo "                      lms runtime select ${BACKEND_FAMILY}@<version>)" ;;
	esac
	echo ""
	echo "Registered bridge entries:"
	local found=0
	while IFS='|' read -r name url; do
		[ -n "$name" ] || continue
		found=1
		served="$(serve_model "$url")"
		if [ -n "$served" ]; then
			echo "  $name -> $url  [serving: $served]"
		else
			echo "  $name -> $url  [NOT serving - start Strata: engine.sh engine-start $name]"
		fi
	done <<< "$(bridge_entries)"
	[ "$found" -eq 0 ] && echo "  (none - run: engine.sh engine-enable)"
	if [ -d "$BRIDGE_ROOT" ] && [ -n "$(find "$BRIDGE_ROOT" -type l 2>/dev/null | head -1)" ]; then
		legacy_state="on"
	else
		legacy_state="off"
	fi
	echo ""
	echo "Legacy symlink proxy: $legacy_state (independent of engine mode)"
}

cmd_engine_enable() { # [model] [url]
	local arg="${1:-}" urlarg="${2:-}"
	local BP line name port ctx key path url eport mroot ph served
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	BP="$(bridge_parent)" || { echo "${BP#ERR|}"; return 1; }
	line="$(resolve_cfg "$arg")" || return 1
	IFS='|' read -r name port ctx key path <<< "$line"

	# Where to point the entry: an explicit url wins; else keep the existing
	# entry's url when that upstream already serves this model; else the config's port.
	url="$urlarg"
	if [ -z "$url" ]; then
		local existing
		existing="$(bridge_entries | awk -F'|' -v n="$name" '$1 == n {print $2}')"
		if [ -n "$existing" ] && [ -n "$(serve_model "$existing")" ]; then
			url="$existing"
		else
			url="http://127.0.0.1:$port"
		fi
	fi
	eport="${url##*:}"

	echo "Installing the bridge backend (Strata = inference engine)..."
	( cd "$BP" && "$PY" -m bridge.installer install --no-models --no-patch-strata \
		--select --protect-port "$eport" --python "$PY" --lms "$LMS_BIN" ) \
		|| { echo "install failed (see output above)"; return 1; }

	mroot="$(models_root)"
	ph="$mroot/strata/$name"
	mkdir -p "$ph" || { echo "cannot create $ph"; return 1; }
	if [ ! -f "$ph/$name.gguf" ]; then
		# The bridge never reads the file's contents; the stub exists only so LM
		# Studio indexes a picker entry (the official 24-byte GGUF stub).
		( cd "$BP" && "$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); from bridge.wizard import GGUF_STUB; open(sys.argv[2], 'wb').write(GGUF_STUB)" \
			"$BP" "$ph/$name.gguf" ) || { echo "cannot write placeholder $ph/$name.gguf"; return 1; }
	fi

	local addargs=(config add-model --name "$name" --url "$url" --gguf "$ph/$name.gguf" --protected)
	[ -n "$ctx" ] && addargs+=(--set "props.context_length=$ctx")
	if [ "$key" = "1" ]; then
		local k
		k="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8-sig")).get("api_key",""))' "$path")"
		[ -n "$k" ] && addargs+=(--api-key "$k")
	fi
	( cd "$BP" && "$PY" -m bridge.installer "${addargs[@]}" ) || { echo "add-model failed"; return 1; }

	echo ""
	echo "Bridge entry registered: $name -> $url"
	served="$(serve_model "$url")"
	if [ "$served" = "$name" ]; then
		echo "Strata is serving $name there - ready."
		echo "Load it in LM Studio:  lms load $name -y   (then chat via the LM Studio API)"
	else
		echo "Strata is NOT serving $name on that port yet."
		echo "Start it (headless, background):  engine.sh engine-start $name"
		echo "Loading takes 1-3 minutes; then check:  engine.sh engine-status"
	fi
}

cmd_engine_start() { # [model]
	local arg="${1:-}"
	local BP line name port ctx key path url eport pid log
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	BP="$(bridge_parent)" || { echo "${BP#ERR|}"; return 1; }
	line="$(resolve_cfg "$arg")" || return 1
	IFS='|' read -r name port ctx key path <<< "$line"

	url="$(bridge_entries | awk -F'|' -v n="$name" '$1 == n {print $2}')"
	[ -n "$url" ] || url="http://127.0.0.1:$port"
	eport="${url##*:}"

	if [ -n "$(serve_model "$url")" ]; then
		echo "A Strata server is already answering on $url - nothing to start."
		return 0
	fi
	if [ ! -d "$STRATA_CONTROL" ]; then
		echo "Strata's control folder not found: $STRATA_CONTROL (is Strata installed?)"
		return 1
	fi
	log="$STRATA_INSTALL/$name.headless.log"
	# No command substitution around the launcher: a backgrounded process inside
	# $( ) keeps the captured pipe open and the caller hangs. Detach cleanly and
	# read the pid from $! instead.
	( cd "$STRATA_CONTROL" && exec nohup "$PY" serve/server.py --engine strata --config "$path" \
		--host 127.0.0.1 --port "$eport" > "$log" 2>&1 < /dev/null & echo $! > "$STRATA_INSTALL/$name.headless.pid" )
	pid="$(cat "$STRATA_INSTALL/$name.headless.pid" 2>/dev/null)"
	echo "Started a headless Strata server for $name on port $eport (pid ${pid:-?})."
	echo "Loading the model takes 1-3 minutes. Watch:  tail -f $log"
	echo "When it says loaded, check:  engine.sh engine-status"
}

cmd_engine_resync() {
	# Re-register an entry for every run config; drop entries whose config is gone.
	local BP name port ctx key path url existing cfgnames
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	BP="$(bridge_parent)" || { echo "${BP#ERR|}"; return 1; }
	if [ -z "$(cfg_json)" ]; then
		echo "No Strata run configs in $STRATA_INSTALL - nothing to resync."
		return 0
	fi
	cfgnames="$(cfg_json | cut -d'|' -f1)"
	while IFS='|' read -r name url; do
		[ -n "$name" ] || continue
		if ! echo "$cfgnames" | grep -Fxq -- "$name"; then
			( cd "$BP" && "$PY" -m bridge.installer config remove-model --name "$name" ) \
				&& echo "removed stale entry: $name (its run config is gone)"
		fi
	done <<< "$(bridge_entries)"
	while IFS='|' read -r name port ctx key path; do
		[ -n "$name" ] || continue
		cmd_engine_enable "$name" >/dev/null && echo "synced: $name"
	done <<< "$(cfg_json)"
	echo "Resync done. Check: engine.sh engine-status"
}

cmd_engine_disable() {
	# Hand the GGUF engine selection back to llama.cpp so other models keep
	# working natively. The backend stays installed; engine-enable restores it.
	local name url norm bd fb
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	# Unload whatever bridge-backed models are loaded. LM Studio identifiers can
	# differ from the bridge entry names (subfolders show as "family@variant"),
	# so match on the normalized form ("@" treated as "-").
	local entries
	entries="$(bridge_entries)"
	while read -r norm; do
		[ -n "$norm" ] || continue
		while IFS='|' read -r name url; do
			[ -n "$name" ] || continue
			if [ "${norm//@/-}" = "$name" ]; then
				"$LMS_BIN" unload "$norm" >/dev/null 2>&1
				break
			fi
		done <<< "$entries"
	done <<< "$("$LMS_BIN" ps 2>/dev/null | awk 'NR>1 && $1 != "" {print $1}')"
	bd="$(backend_dir)"
	if [ -n "$bd" ] && [ -f "$bd/bridge.json" ]; then
		fb="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8-sig")).get("fallback_backend",""))' "$bd/bridge.json" 2>/dev/null)"
	fi
	if [ -n "$fb" ] && [ -d "$fb" ]; then
		# lms wants the name@version alias, not the backend folder name:
		# <family>-<version>  ->  <family>@<version>  (split on the LAST hyphen)
		local folder alias
		folder="$(basename "$fb")"
		alias="${folder%-*}@${folder##*-}"
		if "$LMS_BIN" runtime select "$alias" >/dev/null 2>&1; then
			echo "GGUF engine handed back to: $alias"
		else
			echo "Note: could not auto-select $alias — run: lms runtime ls"
		fi
	else
		echo "Note: no llama.cpp fallback recorded; select one with: lms runtime ls"
	fi
	echo "Engine mode disabled (backend still installed). Restore: engine.sh engine-enable"
}

cmd_engine_uninstall() {
	local BP name url bd
	PY="$(find_py)" || { echo "${PY#ERR|}"; return 1; }
	BP="$(bridge_parent)" || { echo "${BP#ERR|}"; return 1; }
	( cd "$BP" && "$PY" -m bridge.installer uninstall --python "$PY" --lms "$LMS_BIN" ) \
		|| echo "note: installer uninstall reported a problem (see above)"
	# Remove placeholder-only folders the installer's prune cannot see (not symlinks).
	bd="$(backend_dir)"
	local mroot
	mroot="$(models_root)"
	while IFS='|' read -r name url; do
		[ -n "$name" ] || continue
		local d="$mroot/strata/$name" small=1 f
		[ -d "$d" ] || continue
		for f in "$d"/*; do
			[ -f "$f" ] && [ "$(stat -f%z "$f")" -gt 64 ] && small=0
		done
		if [ "$small" -eq 1 ]; then rm -rf "$d"; echo "removed placeholder folder: $d"; fi
	done <<< "$(bridge_entries)"
	echo "Strata Bridge engine mode removed. Legacy symlink mode was not touched."
}

cmd="${1:-engine-status}"
[ $# -gt 0 ] && shift
case "$cmd" in
	engine-status) cmd_engine_status ;;
	engine-list) cmd_engine_list ;;
	engine-enable) cmd_engine_enable "${1:-}" "${2:-}" ;;
	engine-start) cmd_engine_start "${1:-}" ;;
	engine-resync) cmd_engine_resync ;;
	engine-disable) cmd_engine_disable ;;
	engine-uninstall) cmd_engine_uninstall ;;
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