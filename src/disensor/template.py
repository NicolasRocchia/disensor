"""Scaffolding of a new artifact: `disensor new`.

Generates a template prefilled with what git already knows (repository,
commits, timestamp) and markers that do not pass validation until filled in.
A template that validates while empty would be cosmetic compliance from
the factory.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sys
import uuid

from . import gitctx
from pathlib import Path
from .commitments import plan_commitments
from .gate import GateFailure, _was_declaration, canonical_repo_path, classify_changes
from .reviewers import CATALOG
from .rules import CURRENT


def _git(args: list[str], cwd: Path) -> str:
    r = gitctx.run_git(args, cwd)
    return r.stdout.strip() if r.returncode == 0 else ""


def template(gate: str, level: str, profile: str, cwd: Path) -> dict:
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    remote = _git(["config", "--get", "remote.origin.url"], cwd) or "FILL_IN_repository"
    head = _git(["rev-parse", "HEAD"], cwd) or "FILL_IN"
    base = _git(["merge-base", "HEAD", "origin/main"], cwd) or _git(
        ["merge-base", "HEAD", "origin/master"], cwd
    )
    a: dict = {
        "schema": CURRENT,
        "profile": profile,
        "event": {
            "event_id": str(uuid.uuid4()),
            "created_at": now,
            "repository": remote,
            "head_commit": head,
            "gate": gate,
            "criticality_level": level,
            "abbreviated_path": {"used": False},
        },
        "actors": {
            # El modelo se pide, no se inventa: estaba escrito un valor concreto
            # que no es un modelo, y R4 contrasta familia y modelo del generador
            # contra los del revisor, asi que ahi un dato inventado le miente a
            # la regla. La familia queda con el caso mayoritario porque es un
            # enum y no admite marcador; el hueco de al lado obliga a mirarla.
            # Con `new --round` las dos vienen de lo que se declaro en la ronda.
            "generator": {"family": "anthropic", "model": "FILL_IN_generator_model"},
            "reviewers": [
                {
                    "reviewer_id": "r1",
                    "family": "openai",
                    "model": "FILL_IN_reviewer_model",
                    # La independencia se declara siempre: el valor que viene es
                    # el que el metodo espera, y si la ronda fue degradada hay
                    # que corregirlo Y agregar su item de residuo. Dejarlo como
                    # viene cuando no fue asi es declarar algo que no paso.
                    "independence": "cross_family",
                    "confinement": {
                        "mode": "read_only_by_instruction",
                        "verified": False,
                        "verification_method": "clean_git_status",
                    },
                }
            ],
            "human_arbiter": {"present": True},
        },
        "findings": [],
        "residue": {
            "declared_absence": True,
            "declaration": "FILL_IN: express declaration of absence, or replace this object with items",
        },
        "metrics": {
            "counts": {
                "total_findings": 0,
                "valid": {"incorporated": 0, "debt_recorded": 0, "owner_decision": 0},
                "false_positives": {"refuted_verifiable": 0, "refuted_interpretive": 0},
                "escalated_open": 0,
            }
        },
    }
    if base:
        a["event"]["base_commit"] = base
    return a


def main_new(args) -> int:
    directory = Path(args.directory)
    directory.mkdir(parents=True, exist_ok=True)
    origenes = getattr(args, "round", None) or []
    if isinstance(origenes, str):
        origenes = [origenes]
    if origenes:
        try:
            if origenes.count("-") > 1:
                raise RoundMismatch("standard input carries one result, so only one --round can be -")
            resultados = [_read_result(origen) for origen in origenes]
            a = from_round(resultados[-1], args.gate, args.level, args.profile, Path.cwd(),
                           directory=args.directory)
            if len(resultados) > 1:
                a["extensions"]["dev.disensor.rounds"] = event_rounds(resultados, args.profile, Path.cwd())
        except (RoundMismatch, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"new: {exc}")
            return 1
    else:
        a = template(args.gate, args.level, args.profile, Path.cwd())
    path = directory / f"{a['event']['event_id']}.json"
    # Bytes y no modo texto: en Windows el modo texto escribe CRLF, y sin
    # .gitattributes la declaracion se versionaba asi (#82).
    path.write_bytes((json.dumps(a, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"Template created: {path}")
    pendientes = len(a.get("plan_followups", []))
    if pendientes:
        print(f"Preloaded {pendientes} commitment(s) of the plans of this pull request as unanswered: "
              "mark each one confirmed, carry it to a finding with plan_origin, or say why it stays open.")
    print("Fill in the FILL_IN_ fields and the findings of the event; then: disensor validate", path)
    print("Note: the template does not validate until filled in. That is intentional.")
    return 0


class RoundMismatch(Exception):
    """The result does not describe what is in front of us right now."""


def _read_result(origen: str) -> dict:
    crudo = sys.stdin.read() if origen == "-" else Path(origen).read_text(encoding="utf-8")
    resultado = json.loads(crudo)
    if not isinstance(resultado, dict):
        raise RoundMismatch(
            "the result is not a JSON object: --round takes the file `disensor round` "
            "wrote with --result, or its standard output"
        )
    return resultado


def event_rounds(resultados: list[dict], profile: str, cwd: Path) -> dict:
    """Every round of one event, oldest first, for `extensions["dev.disensor.rounds"]`.

    The last result is the round the declaration is anchored to and went
    through `from_round`. The earlier ones are not asked for their report on
    disk: only its hash travels. Nothing reads this back: it is declared data,
    like the rest of the extension space (#73).
    """
    ancla = resultados[-1]
    total = len(resultados)
    for n, previo in enumerate(resultados[:-1], start=1):
        donde = f"round {n} of {total}"
        _require_shape(previo)
        version = previo.get("result_version")
        if version not in READABLE_RESULTS:
            raise RoundMismatch(f"{donde} declares {version!r} and this disensor reads {ROUND_RESULT_VERSION}")
        if previo.get("declared", {}).get("reviewer_id") is None:
            raise RoundMismatch(f"{donde} records no reviewer: it never got an answer, so there is no round to record")
        if previo.get("gate") != ancla.get("gate"):
            raise RoundMismatch(
                f"{donde} was a {previo.get('gate')} gate and the last one a {ancla.get('gate')} gate: "
                "the rounds of one event review the same thing"
            )
        uno, otro = previo.get("repository"), ancla.get("repository")
        if uno and otro and not _same_repository(uno, otro):
            raise RoundMismatch(f"{donde} was run in {uno} and the last one in {otro}")

    vistos: set[tuple] = set()
    for n, resultado in enumerate(resultados, start=1):
        clave = (resultado.get("hashes", {}).get("pack_hash"), resultado.get("observed", {}).get("report_hash"))
        if clave in vistos:
            raise RoundMismatch(f"round {n} of {total} is a result already given: each --round is a different round")
        vistos.add(clave)

    # El orden de los flags es lo que se declara, asi que se contrasta con lo
    # unico que git puede decir: cada ronda mira un commit que la siguiente
    # tiene detras. Una ronda de plan no tiene commit y queda en el orden dado.
    for n in range(1, total):
        antes = resultados[n - 1].get("anchors", {}).get("head_oid")
        despues = resultados[n].get("anchors", {}).get("head_oid")
        if not antes or not despues:
            continue
        try:
            en_orden = gitctx.is_ancestor(antes, despues, cwd)
        except gitctx.GitError as exc:
            raise RoundMismatch(f"round {n} of {total} cannot be placed in this repository: {exc}") from exc
        if not en_orden:
            raise RoundMismatch(
                f"round {n} of {total} reviewed {antes[:9]}, which is not behind what round {n + 1} "
                f"reviewed ({despues[:9]}). --round goes oldest first, and every round of one event "
                "looks at the same branch further along"
            )

    entradas = [_round_entry(resultado, profile) for resultado in resultados]
    out: dict = {"count": total}
    segundos = [entrada.get("reviewer_seconds") for entrada in entradas]
    if all(s is not None for s in segundos):
        out["reviewer_seconds_total"] = sum(segundos)
    out["results"] = entradas
    return out


def _moved_by_more_than_declarations(revisado: str, head: str, merge_base: str | None,
                                     evidencia: str | None, cwd: Path) -> str | None:
    if not merge_base or not evidencia:
        return ""
    try:
        repo = gitctx.repo_root(cwd)
        if not gitctx.is_ancestor(revisado, head, repo):
            return ", and it does not descend from what was reviewed"
        cambios = gitctx.changed_status(revisado, head, repo)
    except gitctx.GitError:
        return ""
    prefijo = evidencia + "/"
    for ruta in sorted(cambios):
        relativa = ruta[len(prefijo):] if ruta.startswith(prefijo) else ""
        de_la_evidencia = relativa and "/" not in relativa and relativa.endswith(".json")
        if not (de_la_evidencia
                and not gitctx.path_exists(merge_base, ruta, repo)
                and all(not gitctx.path_exists(rev, ruta, repo) or _was_declaration(rev, ruta, repo)
                        for rev in (revisado, head))):
            return f" ({ruta} is not a declaration of this pull request)"
    return None


def _preloaded_followups(resultado: dict, head: str, directory: str,
                         cwd: Path) -> tuple[list[dict], list[tuple[str, list[dict]]]]:
    observado = resultado.get("observed", {})
    try:
        repo = gitctx.repo_root(cwd)
        evidencia = observado.get("evidence_directory") or canonical_repo_path(directory, repo, "--directory")
    except GateFailure:
        return [], []
    merge_base = resultado["anchors"]["merge_base_oid"]
    try:
        estado = gitctx.changed_status(merge_base, head, repo)
        nuevas, _, _ = classify_changes(estado, evidencia, merge_base, head, repo)
        compromisos, diagnosticos = plan_commitments(nuevas, head, repo)
    except gitctx.GitError as exc:
        raise RoundMismatch(f"the plans of this pull request could not be read at HEAD: {exc}") from exc
    for d in diagnosticos:
        print(f"new: {d.path}: {d.detail}; no commitment of it is preloaded")
    entregados = {(c.get("plan_event"), c.get("finding")): c.get("commitment_hash")
                  for c in observado.get("commitments", [])}
    filas: list[dict] = []
    por_causa: dict[str, list[dict]] = {causa: [] for causa in FILL_COMMITMENTS}
    for c in compromisos:
        entregado = entregados.get(c.pair)
        if entregado == c.commitment_hash:
            causa = "not_answered"
        elif entregado is None:
            causa = "not_delivered"
        else:
            causa = "changed_after_round"
        filas.append({"plan_event": c.plan_event, "finding": c.finding,
                      "commitment_hash": c.commitment_hash, "outcome": "unanswered", "cause": causa})
        por_causa[causa].append({"plan_event": c.plan_event, "finding": c.finding})
    return filas, [(causa, pares) for causa, pares in por_causa.items() if pares]


def _after(d: dict, clave: str, nueva: str, valor) -> dict:
    out = {}
    for k, v in d.items():
        out[k] = v
        if k == clave:
            out[nueva] = valor
    return out


def _round_entry(resultado: dict, profile: str) -> dict:
    anclas = resultado.get("anchors", {})
    observado = resultado.get("observed", {})
    hashes = resultado.get("hashes", {})
    entrada: dict = {"result_version": READABLE_RESULTS[resultado["result_version"]]}
    # En el perfil minimizado un texto de la extension solo puede ser un
    # sha256, y un OID de git no lo es: los commits van solo en el completo.
    if profile != "minimized":
        for clave, origen in (("base_oid", "merge_base_oid"), ("head_oid", "head_oid")):
            if anclas.get(origen):
                entrada[clave] = anclas[origen]
    for clave, valor in (("pack_hash", hashes.get("pack_hash")), ("report_hash", observado.get("report_hash")),
                         ("material_hash", hashes.get("material_hash"))):
        if valor:
            entrada[clave] = valor
    segundos = _reviewer_seconds(resultado)
    if segundos is not None:
        entrada["reviewer_seconds"] = segundos
    entrada["attempts"] = len(observado.get("attempts", []))
    return entrada


def from_round(resultado: dict, gate: str, level: str, profile: str, cwd: Path,
               directory: str = ".residue") -> dict:
    """Build the template from what the runner observed, anchored to that round.

    The template resolves HEAD and the merge base when it is created, and that
    is wrong the moment anything was incorporated: the reviewer looked at A, a
    finding got fixed, HEAD moved to B, and a declaration built afterwards would
    say B was reviewed. The gate would catch it later by staleness, but by then
    the record already claimed something that did not happen. The anchors come
    from the result, literally, and a HEAD moved by anything but declarations of
    the pull request is refused here.
    """
    _require_shape(resultado)
    version = resultado.get("result_version")
    if version not in READABLE_RESULTS:
        if version == "disensor/round-result/v1":
            # Con nombre, porque es el caso que va a pasar: un resultado guardado
            # antes del cambio. Su pack_hash llevaba la ruta local del worktree,
            # la rama y la ruta temporal del informe, y no se puede convertir:
            # la ronda se corre de nuevo.
            raise RoundMismatch(
                "the result is a v1 round: its pack_hash covered the local path of the "
                "worktree, the branch name and the temporary path of the report, so nobody "
                "but that machine could recompute it. Run the round again with this disensor"
            )
        if version == "disensor/round-result/v2":
            # El preambulo del paquete cambio (#91): la regla contra
            # instrucciones en el material distingue destinatario. El
            # pack_hash de un resultado v2 es de una forma que este disensor
            # ya no arma, asi que no se convierte: la ronda se corre de nuevo.
            raise RoundMismatch(
                "the result is a v2 round: the preamble of the package changed after 0.11.0 "
                "(#91), so the pack_hash it records is not the one this disensor would build "
                "for the same event. Run the round again with this disensor"
            )
        if version == "disensor/round-result/v3":
            # El preambulo cambio otra vez (#88): dice como correr la suite sin
            # dejar nada nuevo adentro del checkout. Mismo criterio que v2: el
            # pack_hash de un resultado v3 es de una forma que este disensor ya
            # no arma, asi que no se convierte y la ronda se corre de nuevo.
            raise RoundMismatch(
                "the result is a v3 round: the confinement of the package changed after 0.12.1 "
                "(#88), so the pack_hash it records is not the one this disensor would build "
                "for the same event. Run the round again with this disensor"
            )
        raise RoundMismatch(
            f"the result declares {version!r} and this disensor reads {ROUND_RESULT_VERSION}"
        )
    anclas = resultado.get("anchors", {})
    observado = resultado.get("observed", {})
    declarado = resultado.get("declared", {})

    if declarado.get("reviewer_id") is None:
        raise RoundMismatch(
            "the result records no reviewer: that round never got an answer, and there is "
            "nothing to declare about it"
        )

    # La compuerta declarada tiene que ser la que se corrio. Sin esto, una ronda
    # de diff se podia declarar como plan: el artefacto decia `gate: plan` con
    # el revisor y el hash de una ronda que miro un rango de git, y servia donde
    # la politica acepta compuerta de plan sin que nadie hubiera visto un plan.
    if resultado.get("gate") and resultado["gate"] != gate:
        raise RoundMismatch(
            f"the round was a {resultado['gate']} gate and this declaration says {gate}. "
            "The artifact identifies the review that happened, and relabelling it would make "
            "it cover something nobody reviewed"
        )

    # Y el repositorio, porque forks y clones comparten OID todo el tiempo: sin
    # comparar la identidad, un resultado producido en otro repositorio pasaba
    # solo por coincidir el commit, y la declaracion copiaba la identidad ajena.
    esperado = resultado.get("repository")
    if esperado:
        actual = gitctx.canonical_repository(cwd)
        if actual and not _same_repository(esperado, actual):
            raise RoundMismatch(
                f"the round was run in {esperado} and this is {actual}. Commit ids are shared "
                "between forks and clones, so matching HEAD is not enough to say it is the "
                "same repository"
            )

    head_actual = _git(["rev-parse", "HEAD"], cwd)
    if anclas.get("head_oid") and head_actual and anclas["head_oid"] != head_actual:
        ajeno = _moved_by_more_than_declarations(
            anclas["head_oid"], head_actual, anclas.get("merge_base_oid"),
            observado.get("evidence_directory"), cwd)
        if ajeno is not None:
            raise RoundMismatch(
                f"the round reviewed {anclas['head_oid'][:9]} and HEAD is now {head_actual[:9]}. "
                f"Whatever moved it was not reviewed{ajeno}: run the round again over what is going "
                "to be merged. The rule is the freshness of the material, not the verdict of the report"
            )

    informe = observado.get("report_path")
    if informe and observado.get("report_hash"):
        ruta = Path(informe)
        if not ruta.exists():
            raise RoundMismatch(f"the report of the round is not at {ruta}")
        actual = "sha256:" + hashlib.sha256(ruta.read_bytes()).hexdigest()
        if actual != observado["report_hash"]:
            raise RoundMismatch(
                "the report changed since the round emitted its result. What is declared has to "
                "be what the reviewer wrote"
            )

    a = template(gate, level, profile, cwd)
    if resultado.get("repository"):
        a["event"]["repository"] = resultado["repository"]
    if anclas.get("head_oid"):
        a["event"]["head_commit"] = anclas["head_oid"]
    if anclas.get("merge_base_oid"):
        a["event"]["base_commit"] = anclas["merge_base_oid"]
    elif "base_commit" in a["event"]:
        del a["event"]["base_commit"]

    # El generador que la ronda declaro, si lo trae: la plantilla dejo de
    # inventarlo, asi que sin este dato el hueco queda a la vista en vez de
    # llenarse solo con una familia y un modelo que nadie dijo.
    generador = declarado.get("generator") or {}
    if generador.get("family"):
        a["actors"]["generator"]["family"] = generador["family"]
    if generador.get("model"):
        a["actors"]["generator"]["model"] = generador["model"]

    revisor = a["actors"]["reviewers"][0]
    revisor["reviewer_id"] = "r1"
    revisor["family"] = declarado["family"]
    revisor["model"] = declarado.get("model") or "FILL_IN_reviewer_model"
    revisor["independence"] = declarado["independence"]
    # UN solo endurecimiento efectivo, para el revisor y para su item de
    # residuo: consultado dos veces, uno podia decir `verified` mientras el
    # otro no abria el item, o al reves. Y `verified` se conserva solo con la
    # evidencia de la politica vigente (#108): un resultado de un runner
    # anterior lo declara sin haber aislado nada, y baja.
    efectivo = _effective_hardening(resultado)
    if efectivo:
        revisor["hardening"] = efectivo
    hashes = resultado.get("hashes", {})
    if hashes.get("prompt_hash"):
        revisor["prompt_hash"] = hashes["prompt_hash"]

    # `verified` en false, y no por prudencia decorativa: el esquema define ese
    # campo como la verificacion de que el revisor no modifico el repositorio, y
    # lo que el runner hizo fue mirar `git status` antes y despues. Eso no ve
    # escrituras fuera del arbol, ni ignorados, ni .git/, ni la red. Prellenarlo
    # en true seria declarar mas de lo que se observo.
    revisor["confinement"] = {
        "mode": "read_only_by_instruction",
        "verified": False,
        "verification_method": "clean_git_status",
    }

    razon = _fallback_from(resultado)
    if declarado["independence"] != "cross_family":
        revisor["fallback_reason"] = razon

    items: list[dict] = []
    if declarado["independence"] != "cross_family":
        items.append({
            "id": f"r{len(items) + 1}",
            "class": "reviewer_correlation",
            "reviewer_ref": "r1",
            "requires_human_attention": True,
            "description": FILL_CORRELATION,
        })
    if efectivo == "unverified":
        degradado = declarado.get("hardening") == "verified"
        items.append({
            "id": f"r{len(items) + 1}",
            "class": "reviewer_hardening_gap",
            "reviewer_ref": "r1",
            "requires_human_attention": True,
            "description": FILL_HARDENING_EVIDENCE if degradado else FILL_HARDENING,
        })
    binarios = (resultado.get("observed") or {}).get("binary_files") or []
    if binarios:
        nombres = [b.get("new_path") or b.get("old_path") or "?" for b in binarios]
        mostrados = ", ".join(nombres[:5]) + (f" and {len(nombres) - 5} more" if len(nombres) > 5 else "")
        plantilla = FILL_BINARIES_MINIMIZED if profile == "minimized" else FILL_BINARIES
        items.append({
            "id": f"r{len(items) + 1}",
            "class": "execution_gap",
            "gap_reason": "other",
            "requires_human_attention": True,
            "description": plantilla.format(n=len(binarios), files=mostrados),
        })
    filas: list[dict] = []
    if gate == "diff" and head_actual and anclas.get("merge_base_oid"):
        filas, pendientes = _preloaded_followups(resultado, head_actual, directory, cwd)
        for causa, pares in pendientes:
            item = {
                "id": f"r{len(items) + 1}",
                "class": "execution_gap",
                "gap_reason": "commitment_unanswered",
                "requires_human_attention": True,
                "plan_origin": pares,
            }
            texto = FILL_COMMITMENTS[causa] if profile != "minimized" else FILL_COMMITMENTS_MINIMIZED.get(causa)
            if texto:
                item["description"] = texto
            items.append(item)
    if items:
        a["residue"] = {"items": items}
    if filas:
        a = _after(a, "residue", "plan_followups", filas)

    # Solo lo que un tercero puede contrastar: los hashes. `tree_unchanged` era
    # un literal (si el arbol cambia no hay resultado) y ya viaja como
    # `confinement.verified: false`; la cantidad de intentos no deja rastro en
    # ningun lado. El ordinal de la version va en numero, no en texto, para que
    # el perfil minimizado lo admita y un lector distinga un pack_hash v1, que
    # nadie puede recomputar, de uno canonico. Con el ordinal y `prompt_hash`
    # del revisor la declaracion lleva lo que hace falta para recomputar: la
    # forma del paquete y el brief. La version de disensor queda en el
    # resultado y no entra aca: es texto, el perfil minimizado exige valores
    # opacos, y es procedencia, no contrato (un checkout entre releases lleva
    # el literal de la ultima publicada); el campo `run` de v0.5 la llevara.
    # Los segundos del revisor (#98) son la excepcion a "solo hashes": no los
    # contrasta nadie, pero el runner los midio, y sin ellos el costo de la
    # ronda no tenia ningun numero en ningun lado.
    ronda = {
        "result_version": READABLE_RESULTS[resultado["result_version"]],
        "pack_hash": hashes.get("pack_hash"),
        "report_hash": observado.get("report_hash"),
    }
    if hashes.get("material_hash"):
        ronda["material_hash"] = hashes["material_hash"]
    # El tiempo de pared del revisor que escribio el informe, en segundos
    # enteros: lo unico del costo de la ronda que el runner vio. No es
    # `metrics.extra_time_sec`, que el esquema define de punta a punta
    # (verificacion, reescritura, refutacion) y que solo la persona puede
    # medir; es su piso, y va aca como numero para que el perfil minimizado lo
    # admita. Un resultado anterior a #98 no lo trae, y entonces no va.
    segundos = _reviewer_seconds(resultado)
    if segundos is not None:
        ronda["reviewer_seconds"] = segundos
    # Como se dio el consentimiento que mando el material al revisor que
    # escribio el informe (#84). Tampoco lo contrasta nadie: el registro de la
    # maquina es un archivo que su usuario edita. Pero un consentimiento dado
    # sin terminal, por un agente o un script, tiene que quedar a la vista de
    # quien lee la declaracion y no solo de quien corrio la ronda. En el perfil
    # minimizado van los booleanos y nada mas: la fecha y la version son texto,
    # y la extension tiene que ser opaca.
    consentimiento = _consent_of(resultado, profile)
    if consentimiento is not None:
        ronda["consent"] = consentimiento
    a["extensions"] = {"dev.disensor.round": ronda}
    return a


def _require_shape(resultado: dict) -> None:
    """Refuse a result whose parts are not what `disensor round` writes.

    Everything below reads the result as nested objects holding text. A file
    that was edited by hand, cut short or produced by something else can be
    well-formed JSON and still put a list where an object goes.
    """

    def malformed(what: str) -> RoundMismatch:
        return RoundMismatch(
            f"the result is malformed: {what}. --round takes what `disensor round` wrote, "
            "as it wrote it"
        )

    def an_object(parent: dict, key: str, name: str) -> dict:
        value = parent.get(key, {})
        if not isinstance(value, dict):
            raise malformed(f"`{name}` is not an object")
        return value

    def texts(parent: dict, keys: tuple, prefix: str) -> None:
        for key in keys:
            if parent.get(key) is not None and not isinstance(parent[key], str):
                raise malformed(f"`{prefix}{key}` is not text")

    texts(resultado, ("result_version", "gate", "repository"), "")
    texts(an_object(resultado, "anchors", "anchors"), ("head_oid", "merge_base_oid"), "anchors.")
    texts(an_object(resultado, "hashes", "hashes"), ("prompt_hash", "pack_hash", "material_hash"), "hashes.")

    observed = an_object(resultado, "observed", "observed")
    texts(observed, ("report_path", "report_hash"), "observed.")
    attempts = observed.get("attempts", [])
    if not isinstance(attempts, list) or not all(isinstance(i, dict) for i in attempts):
        raise malformed("`observed.attempts` is not a list of objects")
    texts(observed, ("evidence_directory",), "observed.")
    for key, fields in (("commitments", ("plan_event", "finding", "commitment_hash")),
                        ("commitment_diagnostics", ("path", "reason", "detail"))):
        listed = observed.get(key, [])
        if not isinstance(listed, list) or not all(isinstance(i, dict) for i in listed):
            raise malformed(f"`observed.{key}` is not a list of objects")
        for entry in listed:
            texts(entry, fields, f"observed.{key}[].")

    declared = an_object(resultado, "declared", "declared")
    texts(declared, ("reviewer_id", "family", "model", "independence", "hardening"), "declared.")
    if declared.get("generator") is not None:
        texts(an_object(declared, "generator", "declared.generator"), ("family", "model"), "declared.generator.")
    if declared.get("reviewer_id") is not None:
        for key in ("family", "independence"):
            if declared.get(key) is None:
                raise malformed(f"`declared.{key}` is missing")


FILL_CORRELATION = (
    "FILL_IN: the reviewer did not come from another model family, so the errors it shares "
    "with the generator were not covered by this round. Say which ones you consider open."
)
FILL_HARDENING = (
    "FILL_IN: the adapter's hardening is not verified, so the material under review could "
    "have addressed the reviewer before the brief did. Say what you did about it."
)
FILL_BINARIES = (
    "FILL_IN: {n} file(s) reached the reviewer as a binary marker, so their content was not in "
    "its diff: {files}. Say whether the reviewer read both sides from the checkout, and delete "
    "this item if it did."
)
FILL_BINARIES_MINIMIZED = (
    "FILL_IN: {n} file(s) reached the reviewer as a binary marker, so their content was not in "
    "its diff; the round result names them under observed.binary_files. Delete this item if "
    "the reviewer read both sides from the checkout. Otherwise write which files went unread "
    "where your team keeps that record, put its sha256 in description_hash (disensor hash "
    "<file>), and delete this description, which the minimized profile does not admit."
)
FILL_HARDENING_EVIDENCE = (
    "FILL_IN: the round declared verified hardening, but its result carries no evidence that "
    "the isolation policy the recipe requires now ran on a platform and CLI version the "
    "hostile test covered: it ran with an earlier adapter, or with a CLI version nobody "
    "tested against a hostile machine profile, so the machine's own instruction sources "
    "(global AGENTS.md, user skills) may have reached the reviewer before the brief did. "
    "Say what you did about it."
)
FILL_COMMITMENTS = {
    "not_answered": (
        "FILL_IN: the diff round received these commitments of a plan of this pull request. "
        "For each one, set its row in plan_followups to confirmed if the change carries it out, "
        "or to finding if the report says it falls short, and take its pair out of this item; "
        "delete the item when it is empty. A commitment that stays here needs the reason "
        "nobody can tell whether the change carries it out."
    ),
    "not_delivered": (
        "The diff round did not receive these commitments: the plan that carries them reached the "
        "pull request after the round, or the round could not read it. Nobody checked them "
        "against the change."
    ),
    "changed_after_round": (
        "These commitments changed after the diff round received them: what the round checked is "
        "not what the plan commits to now, and nobody checked the current text against the change."
    ),
}
FILL_COMMITMENTS_MINIMIZED = {
    "not_answered": (
        "FILL_IN: the diff round received these commitments. Set each row in plan_followups to "
        "confirmed or finding and take its pair out of this item, deleting the item when it is "
        "empty; then delete this description, which the minimized profile does not admit."
    ),
}
ROUND_RESULT_VERSION = "disensor/round-result/v7"
ROUND_RESULT_ORDINAL = 7
# Un v4, un v5 y un v6 se siguen leyendo: la declaracion lleva su ordinal, y con
# el su `pack_hash` se recomputa con la forma de esa version, no con la de esta.
READABLE_RESULTS = {
    "disensor/round-result/v4": 4,
    "disensor/round-result/v5": 5,
    "disensor/round-result/v6": 6,
    ROUND_RESULT_VERSION: ROUND_RESULT_ORDINAL,
}


def _effective_hardening(resultado: dict) -> str | None:
    """The hardening this round EARNED, from what the runner recorded.

    `verified` needs three things: the round declared it, the recipe behind
    the declared reviewer is a verified one, and, when that recipe runs under
    an isolation policy, the successful attempt recorded that very policy on
    a platform and CLI version the hostile test covered (`certified`). A
    result from a runner that predates the policy declares `verified` without
    the evidence, and it is not converted: it is degraded, with its item. So
    is a run on a CLI version nobody tested (ronda diff 3 de #108).
    """
    declarado = resultado.get("declared", {})
    valor = declarado.get("hardening")
    if valor != "verified":
        return valor
    receta = CATALOG.get(declarado.get("reviewer_id") or "")
    if not receta or receta.get("hardening") != "verified":
        return "unverified"
    politica = receta.get("isolation")
    if not politica:
        return "verified"
    for intento in resultado.get("observed", {}).get("attempts", []):
        if intento.get("outcome") == "ok" and intento.get("id") == declarado.get("reviewer_id"):
            con_politica = intento.get("isolation") == politica
            return "verified" if con_politica and intento.get("certified") is True else "unverified"
    return "unverified"


def _reviewer_seconds(resultado: dict) -> int | None:
    """Seconds of the attempt that produced the report, if the runner timed it."""
    revisor = resultado.get("declared", {}).get("reviewer_id")
    for intento in resultado.get("observed", {}).get("attempts", []):
        if intento.get("outcome") == "ok" and intento.get("id") == revisor:
            segundos = intento.get("seconds")
            if isinstance(segundos, int) and not isinstance(segundos, bool) and segundos >= 0:
                return segundos
            return None
    return None


def _consent_of(resultado: dict, profile: str) -> dict | None:
    """The consent behind the attempt that produced the report, as the extension carries it.

    None when that attempt carries none: a local reviewer needs no consent, and
    a result from before 0.15 did not record it. Only the keys and types this
    version writes are copied, so a hand-edited result cannot park free text in
    the extension.
    """
    revisor = resultado.get("declared", {}).get("reviewer_id")
    for intento in resultado.get("observed", {}).get("attempts", []):
        if intento.get("outcome") != "ok" or intento.get("id") != revisor:
            continue
        registro = intento.get("consent")
        if not isinstance(registro, dict) or not isinstance(registro.get("recorded"), bool):
            return None
        if not registro["recorded"]:
            return {"recorded": False}
        booleanos = ("stdin_terminal", "stdout_terminal")
        textos = () if profile == "minimized" else ("given_at", "disensor_version")
        if not all(isinstance(registro.get(k), bool) for k in booleanos) or not all(
            isinstance(registro.get(k), str) for k in textos
        ):
            return {"recorded": False}
        return {"recorded": True, **{k: registro[k] for k in textos + booleanos}}
    return None


def _fallback_from(resultado: dict) -> dict:
    """Why the round settled for less, taken from the attempts when possible.

    Every failed attempt, in order, with its outcome and the start of its
    detail: the previous version kept the first failure only, so a context
    failure in second place vanished, and it mapped anything it did not know
    to `quota_exhausted`, which the runner never observes. The code is
    `reviewer_unavailable` for all of them: that is what the runner saw, a
    reviewer that did not answer; why it did not is in the detail.
    """
    intentos = resultado.get("observed", {}).get("attempts", [])
    fallidos = [i for i in intentos if i.get("outcome") != "ok"]
    if not fallidos:
        return {"code": "no_other_family_available"}
    partes = []
    for intento in fallidos:
        detalle = " ".join(str(intento.get("detail") or "").split())
        parte = f"{intento.get('id')}: {intento.get('outcome')}"
        if detalle:
            parte += f" ({detalle[:160]})"
        partes.append(parte)
    return {
        "code": "reviewer_unavailable",
        "detail": "the better reviewers were tried first and failed: " + "; ".join(partes),
    }


def _same_repository(uno: str, otro: str) -> bool:
    """Two spellings of the same identity, or two different repositories.

    Both sides go through the same normalisation: `git@host:owner/name.git` and
    `https://host/owner/name` are the same place. The HOST stays part of the
    identity, because a mirror on another service shares the commits and is not
    the same repository, which is precisely what this check separates.
    """
    return gitctx.normalize_repository(uno) == gitctx.normalize_repository(otro)
