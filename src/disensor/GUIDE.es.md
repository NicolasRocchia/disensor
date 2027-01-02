# Cómo se llena una declaración de residuo (residue/v0.5)

> **Traducción.** La versión normativa es [`GUIDE.md`](GUIDE.md), en inglés, que
> es la que imprime `disensor guide`. Si las dos difieren, manda la inglesa:
> dos guías normativas harían que el mismo evento se llenara distinto según el
> idioma del repositorio.

Esta es la traducción castellana de la guía para llenar el artefacto que
`disensor new` crea bajo `.residue/`. Viaja adentro del paquete junto a la
inglesa, que es la que `disensor guide` imprime, después del runbook del
evento. Lo que `disensor init` instala como skill de Claude Code es ese
runbook, no esta guía; la skill manda acá para cada campo.

El validador (`disensor validate`) hace cumplir buena parte de lo que está
descrito acá, pero no todo: donde hay una regla del validador, esta guía la
nombra, y lo que no se nombra es obligación del método que nadie verifica por
vos. El gate de CI agrega sus propios chequeos, G1 a G11: algunos leen el artefacto
que estás llenando (su nivel, su confinamiento, si el commit revisado pertenece
al pull request) y otros leen el pull request entero (cobertura, testigo de
integración, evidencia de solo agregar, el seguimiento de sus planes). Están documentados en la referencia, no
acá. Llenar el artefacto bien la primera vez sale más barato que iterar contra
sus errores.

## La ronda, y después la declaración

Este es el camino sin runner: una persona le entrega la consigna y el material
al revisor y trae el informe de vuelta. Un agente no lo hace a mano, y el
runbook lo dice. Con `disensor round`, los pasos 1 y 3 son un comando cada
uno: el runner empaqueta la consigna con el material, corre al revisor y ancla
el resultado, y `disensor new --gate <plan|diff|architecture> --level <A|B|C>
--round <resultado>` crea la declaración prellenada con lo que esa ronda
observó (revisor, anclas, hashes), y no con el HEAD que haya cuando la corras.
Los pasos 2, 4, 5 y 6 son los mismos en los dos caminos.

Un evento con más de una ronda lleva todos los resultados, del más viejo al
más nuevo: `--round primero.json --round segundo.json`. El último es la ronda
a la que queda anclada la declaración, con los mismos chequeos que una ronda
sola. Los anteriores tienen que ser de la misma compuerta y del mismo
repositorio y, cuando llevan un commit, revisar uno que la ronda siguiente
tiene detrás; no se les pide el informe en disco. Viajan bajo
`extensions["dev.disensor.rounds"]`: `count`, `reviewer_seconds_total` cuando
todas las rondas se cronometraron, y `results`, una entrada por ronda con sus
hashes, los segundos de su revisor, cuántos intentos llevó y, en el perfil
completo, los commits que revisó. Es dato declarado: ninguna regla y ninguna
compuerta lo lee. Una ronda de plan o de arquitectura no lleva commit, así
que el orden de esas es el que diste.

1. `disensor prompt --gate <plan|diff|architecture>` imprime la consigna adversarial.
   Entregásela, junto con el material bajo revisión, a un revisor de OTRA familia
   de modelo. Con un plan gratuito alcanza. La misma familia que el generador es
   un modo degradado: se puede declarar, con su independencia registrada y su
   propio ítem de residuo, pero no es lo mismo y el registro tiene que decirlo.
   Anotá la hora antes de entregarlo: `metrics.extra_time_sec` es el cronómetro
   del ciclo desde acá hasta la declaración validada, sin la implementación;
   contalo de timestamps o dejalo afuera.
2. Verificá cada hallazgo contra el código real antes de aceptarlo. El revisor
   está decorrelacionado, no acertado, y un hallazgo sin verificar no es un
   hallazgo.
3. `disensor new --gate <plan|diff|architecture> --level <A|B|C>` crea la plantilla,
   prellenada con lo que git sabe (repositorio, commits, fecha, uuid).
4. Completá cada marcador `FILL_IN` y los hallazgos de la ronda. La plantilla no
   valida mientras queden marcadores: es a propósito.
5. `disensor validate .residue/<id>.json`. Corregí hasta que imprima VALID.
6. Commiteá el artefacto solo: `docs(residuo): declara evento <id-corto>`. Nunca
   mezclado con cambios de código. Después, `disensor gate --no-comment --base
   <rama destino> --head HEAD`: en verde escribe `informe-residuo.html` en la
   raíz del repositorio, el informe de todas las declaraciones con el residuo
   primero. Abrilo antes del pull request.

Mandar el material a un revisor fuera de esta máquina necesita el consentimiento
del dueño del repositorio, y un agente nunca lo da: no corre
`disensor reviewer consent`. Cuando `disensor round` sale con 4 porque falta ese
consentimiento, el agente se detiene y le pide al dueño que lo dé. El registro
guarda cómo se dio cada consentimiento (cuándo, con qué disensor, y si la
entrada y la salida estándar eran una terminal); la ronda lo muestra cada vez
que lo usa, y `new --round` lo lleva como `consent` bajo
`extensions["dev.disensor.round"]`. Es lo que vio el proceso, no quién lo
tipeó.

Cuando git mostró archivos de una ronda diff como binarios, el revisor recibió
una línea de marcador por cada uno en lugar de su contenido, y su paquete los
listó con los objetos de los dos lados. `new --round` agrega entonces un ítem
`execution_gap` cuyo `FILL_IN` los nombra. Si el revisor leyó los dos lados de
cada uno, borrá el ítem; si no, dejalo y decí qué quedó sin leer. En el perfil
minimizado el `FILL_IN` no los nombra (están en `observed.binary_files` del
resultado) y el ítem no puede llevar descripción: escribí qué quedó sin leer
donde tu equipo guarda ese registro, poné su sha256 en `description_hash`
(`disensor hash <archivo>`) y borrá la descripción (R15). Es un
recordatorio que bloquea la validación hasta que alguien decida, no un control
por ruta: nada verifica si el revisor los abrió.

Declará lo que pasó, no lo que debería haber pasado. Un evento sin hallazgos y
con una declaración expresa de ausencia es un dato válido, no un fracaso.

## Las tres compuertas

`event.gate` dice qué se sometió a revisión, y cambia lo que las reglas exigen
después. Cada una tiene su propia consigna empaquetada.

- **`plan`**: el plan antes de implementar. El momento más barato para
  equivocarse. Un hallazgo `incorporated` acá es un compromiso: la corrección
  todavía no está escrita, así que desde residue/v0.5 el plan no puede darla
  por verificada (`diff_gate` y `specific_test` fallan, R14). Dejá
  `fix_verification` afuera o usá `pending_in_diff_gate`, y en el perfil
  completo dale al hallazgo una `description`: es lo que se le va a preguntar
  a la ronda de diff. Si la corrección cerró dentro del propio plan, porque el
  plan corregido ya no propone lo que el hallazgo objetaba, decilo con
  `closed_in_plan` y una `reference` que diga dónde; entonces no es un
  compromiso. La revisión del plan sigue siendo opcional: un pull request que
  no declara planes no tiene compromisos y no paga nada por ellos.
- **`diff`**: el cambio antes de mergear. Es la que el gate de CI exige para
  código, y la única donde `incorporated` requiere que la corrección haya
  pasado su propia verificación (`diff_gate` o `specific_test`, regla R7).
  Aplicar la corrección no es cerrar el hallazgo; verificarla sí. Cuando el
  mismo pull request declara un plan, su ronda de diff recibe los compromisos
  de ese plan y la declaración dice qué pasó con cada uno (ver Seguimiento del
  plan).
- **`architecture`**: una decisión de diseño o una comparación de alternativas,
  cuando la pregunta no es si el código está bien sino si la forma lo está.
  Mismo contrato que las otras; lo que cambia es la consigna y el horizonte de
  los hallazgos.

Un repositorio declara en su configuración qué compuerta acepta para qué rutas.
Por defecto todo exige `diff`.

## Seguimiento del plan

Solo un plan declarado en el mismo pull request deja compromisos, y solo uno
escrito bajo residue/v0.5 en el perfil completo: un plan minimizado no lleva
texto que entregar. Un compromiso se nombra por su par, el `event_id` del plan
y el `id` del hallazgo, y lo identifica su huella, `commitment_hash`: el sha256
de su título, su descripción, su ubicación y su `remedy_adjustment`. Editar
cualquiera de esos después de la ronda cambia la huella; editar su severidad o
su verificación, no.

`disensor round --gate diff` encuentra los planes que agrega el pull request y
le entrega sus compromisos al revisor después del material, como datos.
Después `new --round` escribe una fila por compromiso en `plan_followups`,
justo después de `residue`:

- entregado a la ronda: `outcome: unanswered` con `cause: not_answered`, más un
  ítem `execution_gap` con `gap_reason: commitment_unanswered` cuyo `FILL_IN`
  resolvés vos. Leé lo que dijo el revisor y cambiá la fila por lo que pasó.
- no entregado, porque el plan llegó después de la ronda o el resultado es
  anterior al seguimiento: `cause: not_delivered`.
- entregado con otra huella, porque el plan cambió después de la ronda:
  `cause: changed_after_round`.

Los tres resultados, que R14 verifica dentro de la declaración:

- `confirmed`: la ronda verificó que el código cumple el compromiso. Nada más
  en la declaración reclama el par.
- `finding`: la ronda planteó algo sobre él, y ese hallazgo de esta
  declaración lleva el par en `plan_origin`.
- `unanswered`: nadie lo verificó. Un ítem `execution_gap` con
  `gap_reason: commitment_unanswered` lleva el par en `plan_origin`, con
  `requires_human_attention: true` y, en el perfil completo, una descripción
  del porqué. Un ítem por causa, que puede agrupar varios compromisos: en Nivel
  A alcanza entonces una sola `lead_acceptance` para todos (R5).

`new --round` acepta además un HEAD que se movió después de la ronda, siempre
que cada ruta que se movió sea una declaración de este pull request. Cualquier
otro movimiento sigue siendo motivo para correr la ronda de nuevo.

Contra el pull request, G10 pide que cada compromiso de sus planes tenga una
fila con su huella vigente en una declaración de diff que sea testigo del pull
request; entre testigos, gana el resultado negativo. Una fila que nombra un par
que no es compromiso de este pull request falla. Sin un testigo de diff, el
gate anota que el seguimiento no se evaluó y no falla por eso.

## Actores

- `generator`: el asistente que produjo el plan o el diff. `family` es su
  familia de modelo (anthropic, openai, google, meta, mistral, other).
- `reviewers[]`: los asistentes que atacan. Cada uno necesita `reviewer_id` (r1,
  r2...), `family`, `model`, `confinement` e `independence`.
- `reviewers[].independence`: `cross_family` cuando el revisor viene de otra
  familia de modelo, que es lo que el método espera; por debajo,
  `same_family_distinct_model` o `same_model_fresh_context`. La regla R4 ya no
  exige familia distinta de forma absoluta: exige que lo declarado coincida con
  las familias declaradas, así que `cross_family` con dos revisores de la misma
  familia se rechaza. Una independencia degradada además pide `fallback_reason`
  (por qué la ronda se conformó con menos) y un ítem de residuo de clase
  `reviewer_correlation` que nombre a ese revisor: los errores que un modelo
  comparte consigo mismo no los cubrió esta ronda, y eso es residuo. El nivel A
  no lo admite. Por debajo, un repositorio cuya política pone
  `gate.minimum_independence` necesita al menos un revisor de otra familia: sin
  ninguno, la declaración es válida y no cubre nada (G11). Con `disensor round`
  la independencia se calcula, no se elige: otra familia es `cross_family`; la
  familia del generador con otro nombre de modelo, `same_family_distinct_model`;
  un revisor registrado con el nombre que se pasó como `--generator-model`,
  `same_model_fresh_context`. La comparación es literal, así que pasá el nombre
  exacto del modelo, el mismo con que se registró el revisor: sin
  `--generator-model` un revisor de tu familia queda registrado como tu propio
  modelo, la menor independencia que la ronda puede afirmar, y la ronda avisa.
- `reviewers[].hardening`: `verified` si el revisor corrió por un adaptador
  que neutraliza, para versiones y condiciones concretas, las fuentes
  enumeradas que el CLI carga solo antes de tu consigna: los archivos de
  instrucciones del repositorio revisado y, para la receta `codex`, lo que
  agrega la máquina (su `AGENTS.md` global, skills, plugins, apps, hooks,
  memorias, roles de agentes y el entorno heredado), cada una con su prueba
  hostil, y solo en las plataformas y versiones del CLI en que esa prueba
  corrió: la ronda registra la versión del CLI, y cualquier otra
  combinación se declara `unverified`; `unverified` en cualquier otro caso.
  No cubre la configuración administrada ni una escritura del mismo usuario
  entre el chequeo y la corrida. `unverified` no bloquea, pero pide un ítem
  `reviewer_hardening_gap`: el material bajo revisión, o la máquina, puede
  hablarle al revisor antes que tu consigna.
- `reviewers[].prompt_hash`: el hash de la consigna adversarial que recibió el
  revisor. Si usaste la empaquetada, es
  `disensor prompt --gate <plan|diff|architecture> --hash`, y cualquiera puede recomputar ese
  valor desde la misma versión para ver qué pediste realmente. Si escribiste o
  editaste la tuya, hasheá el archivo que usaste de verdad con
  `disensor hash <brief-file>`. En cualquiera de los dos casos, pegá el
  `sha256:...` completo.
- `confinement.mode`: cómo se garantizó que el revisor solo lee (permissions,
  sandbox, read_only_by_instruction, no_confinement). Declará el modo real; el
  gate hace visibles los huecos en lugar de taparlos.
- `confinement.verified`: true SOLO si corriste `git status` después de la
  corrida del revisor y el árbol estaba limpio. Si no, dejalo en false.
- `human_arbiter.present`: tiene que ser true; un evento sin árbitro humano no
  cumple el protocolo (R0).

La delegación adentro de un actor es invisible para este contrato, a propósito.
Un generador o un revisor puede abrirse en agentes, subagentes, scripts o
cualquier otra herramienta interna: el artefacto declara principales, no
procesos, y el principal responde por la salida delegada como si fuera trabajo
propio. Ninguna regla inspecciona cómo un actor produjo lo que firmó, y ninguna
debería; la verificación de confinamiento sobre el working tree ya cubre lo que
los procesos internos del actor hicieron ahí, y `extensions` es el lugar para
declarar la delegación interna cuando revelarla importa. Viene con un matiz
honesto: R4 decorrelaciona los principales declarados. Un actor que
internamente se apoya en la misma familia que su contraparte mantiene la
declaración formalmente cierta mientras debilita la decorrelación estadística, y
la máquina no puede verlo. Pertenece al límite honesto del protocolo: el gate
lee declaraciones; el muestreo humano lee la realidad.

## Hallazgos

Una entrada por cada punto que levantó el revisor. Campos: `id` (h1, h2...),
`origin` (el reviewer_id que lo produjo), `severity` (critical, major, minor,
info), `title`, `description`, `location` (solo en el perfil completo), y:

- `verification.against`: contra qué contrastó el generador el hallazgo antes de
  aceptarlo o refutarlo: `repository` (código, configuración, contratos),
  `execution` (correr tests o el programa), `external_source` (literatura,
  especificaciones de terceros, advisories, documentación externa) o `none`. No
  le creas al revisor: verificá y después decidí. Elegí la clase que la
  verificación tuvo de verdad. Si ninguna es cierta de lo que hiciste, eso es un
  defecto de este vocabulario y hay que reportarlo, no aproximarlo.
- `final_state`, el resultado terminal. Tabla de decisión:
  - `incorporated`: el hallazgo cambió el plan o el código. En la compuerta de
    diff TENÉS que agregar `fix_verification` de tipo `diff_gate` o
    `specific_test` (R7); `pending_in_diff_gate` no es legal ahí. R7 dispara
    solo en la compuerta de diff, así que plan y architecture lo aceptan; un plan bajo residue/v0.5
    no puede declarar una corrección verificada (R14, ver Seguimiento del plan). Si el remedio que propuso el revisor estaba mal y vos lo
    corregiste, registrá `remedy_adjustment`.
  - `debt_recorded`: válido, diferido; requiere `debt_id` (esquema).
  - `owner_decision`: válido, el dueño cambió el alcance, el comportamiento o
    aceptó el riesgo; requiere `risk_record` (esquema).
  - `refuted_verifiable`: falso positivo con prueba. Es el estado que cierra un
    hallazgo **sin tocar el código**, así que es el que más resistencia merece
    de tu parte. Requiere `evidence` con contenido material (`text`, `link` o
    `hash`; ni el objeto vacío ni un string en blanco cuentan, y `text` necesita
    al menos 10 caracteres) y un
    `verification.against` distinto de `none`: refutar algo sin haber verificado
    nada es una contradicción, no una refutación. Anotá qué establece la
    evidencia y qué no. "El test pasó" puede ser plenamente verificable mientras
    "por lo tanto el defecto no existe" no se deduce de eso; cuando sea el caso,
    decilo en `verification.detail`.

    Citá lo mínimo que pruebe el punto: la evidencia vive en git para siempre,
    y este es el campo donde algo sensible se pega sin que nadie lo note. Si el
    fragmento trae identificadores, datos personales o credenciales, usá `hash`
    o `link` en vez de `text`. Y si pegaste un secreto, rotalo; no confíes en
    borrarlo. Reescribir la historia rompe los ids de commit que anclan todo el
    sistema, y git conserva el blob original igual.

    Un patrón que conviene conocer antes de refutar: el revisor reporta los
    archivos de instrucciones del propio repositorio (`AGENTS.md`, `CLAUDE.md`,
    una skill, un runbook) o una declaración anterior en `.residue/` como
    texto dirigido a él. Esos archivos le hablan a quien trabaja en el
    repositorio, y la receta del catálogo con la que corre el runner es la
    que, por sus banderas de endurecimiento, no los carga (#91). Si la ronda
    corrió con esa receta, es `refuted_verifiable`, con `verification.against:
    repository` y, como evidencia, la entrada del registro que corrió (su argv
    y su `hardening`) más lo que el archivo pide de verdad y a quién. Decí qué
    establece eso: que la receta no carga esos archivos, no que el modelo no
    leyó nada. Un revisor que igual se dejó llevar es un hallazgo sobre el
    revisor, y queda declarado.
  - `refuted_interpretive`: falso positivo por juicio; TIENE que aparecer además
    como ítem de residuo (R1) con `requires_human_attention: true` (R8).
  - `escalated_open`: todavía sin decisión; TIENE que aparecer además como ítem
    de residuo (R1).

## Residuo

El corazón de la declaración: lo que la ronda deja para que lo mire una
persona. O `items` o la ausencia expresa, nunca un campo vacío.

- `items[]`: `id` (r1, r2...), `class`, `finding_ref` cuando viene de un
  hallazgo, `requires_human_attention`.
  - `escalation_without_decision`: de cada hallazgo `escalated_open`.
  - `principal_refutation`: de cada hallazgo refutado; agregá `refutation_type`
    (`verifiable` o `interpretive`; el interpretativo fuerza
    `requires_human_attention: true`).
  - `execution_gap`: comportamiento que la ejecución no pudo arbitrar; agregá
    `gap_reason`. En Nivel A un gap de ejecución bloquea el merge hasta que un
    referente técnico lo acepte por escrito (`lead_acceptance`, R5), con una
    `date` que es una fecha y hora RFC 3339 con su zona, como
    `2026-07-15T19:00:00-03:00` (R16): un día suelto se rechaza. Los
    motivos: `environment_not_reproducible`, `third_party_no_test_environment`,
    `unobservable_before_release` (solo la release publicada puede mostrarlo,
    como el paquete o la Action en el tag), `reviewer_confinement` (el
    confinamiento del revisor se sostuvo y le impidió ejercitar algo; un
    confinamiento violado no es esto), `commitment_unanswered` (ver
    Seguimiento del plan) y `other`. El tercero, el cuarto y el quinto existen
    desde residue/v0.5, y desde esa versión `other` tiene que decir qué brecha
    es: una descripción de al menos 10 caracteres además de los blancos, o en
    el perfil minimizado su `description_hash` (R15).
- Ausencia: `"declared_absence": true` más `declaration`, mínimo 30 caracteres
  de texto concreto. Los marcadores genéricos (none, n/a, all resolved,
  ninguno, todo resuelto...) los rechaza R2. Su lista es cerrada y cubre inglés
  y castellano: un marcador equivalente en otro idioma pasa.

## Métricas

`counts` tiene que cerrar exacto contra la lista de hallazgos (R6): cada balde
de `valid.*` y de `false_positives.*` es igual a la cantidad de hallazgos en ese
estado, `escalated_open` lo mismo, y `total_findings` es el largo de la lista.
Contá, no estimes.

Las reglas atrapan menos de lo que esa frase sugiere. R6 compara los conteos
contra la lista siempre que la lista esté, vacía incluida, y en el perfil
completo R10 además la exige y rechaza una lista vacía cuyo `total_findings`
diga otra cosa. Lo que ninguna de las dos puede chequear es si cada hallazgo
lleva el estado terminal correcto: un hallazgo anotado como incorporado cuando
en realidad se refutó deja todos los conteos coherentes. Que los estados estén
bien es tu responsabilidad; el validador atrapa discrepancias, no
clasificaciones equivocadas.

`extra_time_sec` y `token_cost` son el costo del ciclo (sección 11 del
protocolo), y los dos son opcionales. `extra_time_sec` es de punta a punta: las
corridas del revisor, la verificación de cada hallazgo, la reescritura y la
refutación; excluye la implementación. Eso solo lo puede medir quien vivió el
ciclo, así que escribilo si lo cronometraste y dejalo afuera si no. Lo que el
runner sí puede medir es al revisor solo: `disensor new --round` lo lleva como
`reviewer_seconds` bajo `extensions["dev.disensor.round"]`, el tiempo de pared
del intento que produjo el informe. Es un piso de `extra_time_sec`, no un valor
para él: copiarlo ahí declararía que el ciclo costó lo que costó el revisor.
Un valor por debajo suele querer decir que se contó solo lo posterior a la
ronda: `disensor validate` y el gate avisan cuando `extra_time_sec` es menor
que `reviewer_seconds`, y aceptan la declaración igual, porque el espacio de
extensiones no es parte del protocolo y ninguna regla lo lee. `token_cost` se
llena solo con lo que el revisor o el generador reportaron; ninguna receta del
catálogo lo reporta hoy, así que queda a mano. "Contá, no estimes" vale para
los dos.

## Perfil minimizado

R9 remueve el texto libre que cubre: nada de títulos, descripciones ni
ubicaciones en los hallazgos; nada de descripciones en los ítems (un gap de
ejecución `other` lleva en su lugar su `description_hash`, R15); evidencia solo
como `hash`; y rechaza un `repository` que empiece con `http`. Ojo con el
literal: ese chequeo no atrapa `HTTPS://`, `ssh://`, `git://` ni
`git@host:repo`, que son localizadores en claro y hoy pasan.

**Angosta el canal de fuga; no lo cierra.** R9 no alcanza a todo string del
artefacto: `residue.declaration`, `event.pr`, `verification.detail`,
`human_arbiter.id` y `lead_acceptance`, entre otros, siguen admitiendo prosa
libre. `minimized` es una reducción de superficie, no la garantía de que no sale
nada del entorno.

`extensions` no está exento. En el perfil completo acepta cualquier cosa; en el
minimizado todo valor tiene que ser opaco (un hash `sha256:`, un número, un
booleano, `null`, o contenedores de esos) y toda clave tiene que tener forma de
identificador: un nombre, no un mensaje. El espacio de extensión no lo
interpretan las reglas a propósito, que es exactamente por qué el texto libre
estacionado ahí sale del entorno igual que en cualquier otro lugar al que el
perfil no llega. `new --round` lo cumple: en el perfil minimizado el `consent`
de su extensión conserva solo los booleanos, porque la fecha y la versión son
texto.

## Mapa rápido de las etiquetas del validador

R0 falta el árbitro humano; R1 coherencia entre residuo y hallazgos; R2
marcadores genéricos o de plantilla; R3 ruta abreviada sobre casos protegidos;
R4 el revisor comparte la familia del generador; R5 gap de ejecución en Nivel A
sin aceptación del referente; R6 conteos que no cierran; R7 incorporado sin
corrección verificada en la compuerta de diff; R8 refutación interpretativa sin
atención humana; R9 fugas de texto en el perfil minimizado; R10 perfil completo
sin hallazgos; R11 revisor degradado sin su ítem `reviewer_correlation`; R12
endurecimiento no verificado sin su ítem `reviewer_hardening_gap`; R13
identificadores duplicados o referencias a un revisor no declarado; R14
compromisos de un plan y su seguimiento; R15 un gap de ejecución `other` que no
dice cuál; R16 un campo `date-time` que no es una fecha y hora RFC 3339 con su
zona; errores de forma del `schema` (campos requeridos que faltan,
enums equivocados, patrones mal).
