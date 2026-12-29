# Bilan de découverte du module Wi-Fi — Poêle Lasian Eriste (`192.168.1.101`)

Ce document synthétise l'ensemble des sondages **strictement en lecture seule** effectués sur le module Wi-Fi du poêle à granulés **Lasian Eriste** à l'adresse `192.168.1.101`.

---

## 1. Vue d'ensemble & Architecture réseau

- **Cible :** `192.168.1.101:80/tcp`
- **Scan des ports TCP :** Sur 20 ports testés (`23, 80, 443, 502, 1883, 2000, 2323, 3000, 4000, 5000, 5001, 6668, 8000, 8080, 8081, 8883, 8899, 9000, 10001, 49152`), **seul `80/tcp` est ouvert** ; les 19 autres renvoient `ECONNREFUSED (111)`.
- **Protocole identifié :** **TiEmme / 4HEAT Lite (`2WC` / « 2-Ways »)** en **TCP brut** (tableaux JSON UTF-8 sans en-tête HTTP), et non l'ancien protocole 4Heat (`SEL`/`SEC`) ni HTTP.
- **Contraintes réseau et temporelles mesurées :**
  - **Pas de keep-alive TCP :** `1` seule requête JSON par connexion TCP. Une seconde requête envoyée sur le même socket reste sans réponse (`""`).
  - **Batching (`["2WC","N", ...]`):**
    - Lots de **4** commandes valides : fonctionnent de manière fiable (~`612–1382 ms`).
    - Lots de **8** commandes : fonctionnels lorsque les réponses sont rapides (`0058..005F` en `980 ms`, avec `""` pour les registres non mappés), mais échouent en `["ERR","1","4"]` (~`2,5–2,6 s`) si les 8 requêtes nécessitent un échange série complet.
  - **Débit & refroidissement :** Après environ **7 à 9 connexions rapprochées** (ou plusieurs `["ERR","1","4"]` consécutifs), le module peut cesser temporairement de répondre (`""` / timeout) et récupère de lui-même après **15 à 20 s** de pause.

---

## 2. Codes d'erreur et réponses spéciales observés

| Réponse brute | Signification observée | Contexte d'apparition |
|---|---|---|
| `["ERR","1","1"]` | Argument absent ou format de commande `2WC` invalide | `["2WC","0"]` |
| `["ERR","1","4"]` | Sous-commande non supportée ou timeout du bus série (~`2,5–2,8 s`) | `["2WC","1","0320"]`, `0301..0308`, `030B..030C`, `0313..0317`, lots de `8` trop lents, certaines plages `0312` |
| `["ERR","1","5"]` | Protocole / préfixe de commande non reconnu par le module | Commandes 4Heat classiques (`SEL`, `SEC`) et commandes génériques (`INF`, `VER`, `MOD`, `MAC`, `NET`, `STA`, `APL`, `GET`) |
| `""` (réponse vide) | Requête HTTP ignorée, ou saturation / blocage temporaire du module (~`4 s` timeout) | `GET / HTTP/1.0`, batch mixte `0310`+`0320`, `0309..030A`, `030D..030F`, `0318..031B`, ou rafale trop dense |

---

## 3. Inventaire des commandes testées

### 3.1 Commandes hors `2WC` / génériques (non supportées)

Toutes les requêtes suivantes envoyées sur `192.168.1.101:80` ont échoué :
- `["SEL","0"]`, `["SEL","0"]\r\n` → `["ERR","1","5"]`
- `["SEC","3","I30001000000000000","I30002000000000000","I30017000000000000"]` → `["ERR","1","5"]`
- `["INF","0"]`, `["VER","0"]`, `["MOD","0"]`, `["MAC","0"]`, `["NET","0"]`, `["STA","0"]`, `["APL","0"]`, `["GET","0"]` → `["ERR","1","5"]`
- `GET / HTTP/1.0\r\nHost: 192.168.1.101\r\nConnection: close\r\n\r\n` → `""` (vide)
- `["2WC","0"]` → `["ERR","1","1"]`

### 3.2 Sous-commandes `2WC` de lecture (`03XX`)

| Commande envoyée | Statut | Latence typique | Réponse brute / Comportement |
|---|---|---|---|
| `["2WC","1","0300"]` | **Répond (JSON invalide)** | ~660 ms | `b'["2WC","1",\x03]'` — octet brut `0x03` non échappé (provoque une erreur de parsing JSON). |
| `["2WC","1","0310"]` | **Fonctionne** | ~600–883 ms | Trame hexadécimale de **19 octets** : statut temps réel du poêle (voir §4). |
| `["2WC","1","0311"]` | **Fonctionne** | ~644 ms | `["2WC","1","110000523033303030303031"]` → `11` + `0000` + ASCII **`R03000001`** (identifiant firmware/modèle). |
| `["2WC","1","0312XXXX"]` | **Fonctionne** | ~609 ms | Trame hexadécimale de **17 octets** (`12` + ID + données) ou `""` si registre non mappé (voir §5). |
| `["2WC","1","0301"]` .. `0308`, `030B`, `030C` | **Erreur** | ~600–2500 ms | `["ERR","1","4"]` |
| `["2WC","1","0309"]`, `030A`, `030D`..`030F` | **À éviter** | ~3500–3600 ms | Réponse vide `""` ; l'enchaînement `030D..030F` a provoqué un blocage temporaire du module. |
| `["2WC","1","0313"]` .. `0317` | **Erreur** | ~2512–2772 ms | `["ERR","1","4"]` |
| `["2WC","1","0318"]` .. `031B` | **Timeout / vide** | ~4083–4145 ms | `""` (réponse vide) |
| `["2WC","1","0320"]` (et `0330, 0340, 0350, 0380, 03F0, 03FF`) | **Erreur / vide** | ~2500–3638 ms | `["ERR","1","4"]` (ou `""` après saturation) |

---

## 4. Décodage de `["2WC","1","0310"]` (Statut temps réel — 19 octets)

### 4.1 Exemples de trames réelles capturées en direct

| Heure (horloge poêle) | Trame hexadécimale (19 octets) | `b2` | `b3..b4` | `b5` | `b10..b11` | `b12` | `b13` | `b16` | `b17` |
|---|---|---|---|---|---|---|---|---|---|
| `18:55` | `10000000c9050004185500cd10010000003001` | `0` | `201 °C` | `0x05` | `205` (`20,5 °C`) | `0x10` | `1` | `0x00` | `0x30` |
| `19:02` | `10000000cd050004190200cd10010000003001` | `0` | `205 °C` | `0x05` | `205` (`20,5 °C`) | `0x10` | `1` | `0x00` | `0x30` |
| `19:08` | `10000000cb060004190800d230010000013001` | `0` | `203 °C` | `0x06` | `210` (`21,0 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:16` | `10000000bc060004191600d330010000013001` | `0` | `188 °C` | `0x06` | `211` (`21,1 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:19` | `10000000b9060004191900d730010000013001` | `0` | `185 °C` | `0x06` | `215` (`21,5 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:22` | `10000000b8060004192200d730010000013001` | `0` | `184 °C` | `0x06` | `215` (`21,5 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:23` | `10000000ba060004192300da30010000013001` | `0` | `186 °C` | `0x06` | `218` (`21,8 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:24` | `10000000b9060004192400da30010000013001` | `0` | `185 °C` | `0x06` | `218` (`21,8 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:26` | `10000000b7060004192600da30010000013001` | `0` | `183 °C` | `0x06` | `218` (`21,8 °C`) | `0x30` | `1` | `0x01` | `0x30` |
| `19:42` | `100001008b0a0004194200d930000000012801` | `1` | `139 °C` | `0x0A` | `217` (`21,7 °C`) | `0x30` | `0` | `0x01` | `0x28` |
| `19:48` | `100001007c0a0004194800d930000000012801` | `1` | `124 °C` | `0x0A` | `217` (`21,7 °C`) | `0x30` | `0` | `0x01` | `0x28` |
| `19:51` | `10000100770a0004195100d930000000012801` | `1` | `119 °C` | `0x0A` | `217` (`21,7 °C`) | `0x30` | `0` | `0x01` | `0x28` |
| `20:00` | `10000100640a0004200000dc30000000012801` | `1` | `100 °C` | `0x0A` | `220` (`22,0 °C`) | `0x30` | `0` | `0x01` | `0x28` |

### 4.2 Découpage par octet (`0` à `18`)

| Octets | Valeur(s) observée(s) | Statut | Interprétation |
|---|---|---|---|
| `0` | `0x10` | **Confirmé** | Écho de la sous-commande `0x10` (`0310`). |
| `1` | `0x00` | *À confirmer* | État principal / drapeau global (`0x00` constant durant les tests). |
| `2` | `0x00` → `0x01` | *À confirmer* | Indicateur d'arrêt / stand-by / alarme (`0x00` en chauffe, `0x01` pendant l'extinction / `rec. allumage`). |
| `3..4` | `0x00C9` → `0x0064` (`201` → `100`) | **Confirmé** | **Température des fumées en °C (entier 16 bits big-endian)** : `205 °C → 183 °C → 139 °C → 100 °C` pendant le refroidissement, corrélée à `0312FFFF` (où `b10=0`). |
| `5` | `0x05` → `0x06` → `0x0A` | **Partiellement confirmé** | **État / phase de fonctionnement :** `0x05` (`5`) = Marche, `0x06` (`6`) = Modulation (atteinte à `21,0 °C`), `0x0A` (`10`) = Extinction / `rec. allumage`. |
| `6` | `0x00` | *À confirmer* | Réservé / drapeau (`0x00`). |
| `7` | `0x04` | *À confirmer* | Jour de la semaine ou niveau de puissance (`4` = jeudi le 17/12/2026, ou P4 — à vérifier sur un autre jour). |
| `8..9` | `0x18 0x55` → `0x20 0x00` | **Confirmé** | **Heure interne du poêle en BCD (`HH:MM`)** : `18:55` → `19:02` → `19:08` → `19:26` → `19:42` → `20:00`. |
| `10..11` | `0x00CD` → `0x00DC` (`205` → `220`) | **Confirmé** | **Température ambiante en dixièmes de °C** (`20,5 °C` → `22,0 °C`), validée en direct face à la télécommande radio (`21,9–22,0 °C`). |
| `12` | `0x10` → `0x30` | *À confirmer* | Champ de drapeaux binaires (bit `0x20` passé à `1` en même temps que `b5=0x06` et `b16=0x01`). |
| `13` | `0x01` → `0x00` | *À confirmer* | Drapeau de chauffe active (`0x01` en marche/modulation, `0x00` en extinction / `rec. allumage`). |
| `14..15` | `0x0000` | *À confirmer* | Inconnu (`0x0000`). |
| `16` | `0x00` → `0x01` | *À confirmer* | Drapeau passé à `0x01` lorsque `b5` a quitté `0x05`. |
| `17` | `0x30` → `0x28` | *À confirmer* | Paramètre / masque d'état (`0x30` en marche/modulation, `0x28` en extinction / `rec. allumage`). |
| `18` | `0x01` | *À confirmer* | Drapeau / version trame (`0x01`). |

---

## 5. Registres paramétriques `["2WC","1","0312XXXX"]` (17 octets)

### 5.1 Structure binaire d'un enregistrement (17 octets = 34 caractères hex)

| Octets | Type | Rôle |
|---|---|---|
| `0` | `uint8` | Toujours `0x12` (écho sous-commande `0312`) |
| `1..2` | `uint16` BE | Identifiant du registre (`XXXX`) |
| `3..4` | `uint16` / `int16` BE | **Valeur courante** (diviser par `10` si octet `10` = `1`) |
| `5..6` | `uint16` / `int16` BE | **Borne minimale** |
| `7..8` | `uint16` / `int16` BE | **Borne maximale** |
| `9` | `uint8` | **Accès :** `0` = lecture/écriture (RW), `1` = lecture seule (RO) |
| `10` | `uint8` | **Décimales :** `0` = entier brut, `1` = valeur en dixièmes (`÷ 10`) |
| `11..12` | `uint16` BE | **Pas (step)** d'incrément |
| `13..14` | `uint16` BE | **Valeur secondaire / cible instantanée** (observée sur `0001` et `0004`) |
| `15..16` | `uint16` BE | Réservé (`0x0000`) |

### 5.2 Inventaire complet des registres ayant répondu

| ID Hex (Déc) | Trame brute | Val (brut / formaté) | Min..Max | Accès (`b9`) | Déc. (`b10`) | Pas (`b11..12`) | `b13..14` | Interprétation |
|---|---|---|---|---|---|---|---|---|
| `0000` (`0`) | `1200000000000000000000000000000000` | `0` | `0..0` | `0` | `0` | `0` | `0` | Registre nul / en-tête |
| `0001` (`1`) | `1200010640012c0af00100000a06400000` *(puis `05fa` / `1530`)* | `1600` → `1530` | `300..2800` | `1` (RO) | `0` | `10` | `1600` → `1530` *(et `1540` vu en batch)* | Mesure dynamique (plage `300..2800`, pas `10` ; ex. vitesse ventilateur fumées RPM ou régime moteur) |
| `0002` (`2`) | `120002008c000000e60100000100000000` | `140` | `0..230` | `1` (RO) | `0` | `1` | `0` | **Tension ventilateur ambiant en V (confirmée : `140 V` en `V1` jusqu'à `220 V` en `V6`)** |
| `0004` (`4`) | `120004027100000bb80100000a02760000` | `625` | `0..3000` | `1` (RO) | `0` | `10` | `630` | Mesure dynamique RO `0..3000`, pas `10` |
| `003C` (`60`) | `12003c0000000000010100000100000000` | `0` | `0..1` | `1` (RO) | `0` | `1` | `0` | Drapeau booléen RO (`0` ou `1`) |
| `003D` (`61`) | `12003d0000000000010100000100000000` | `0` | `0..1` | `1` (RO) | `0` | `1` | `0` | Drapeau booléen RO (`0` ou `1`) |
| `0058` (`88`) | `1200580000006401900001000100000000` | `0` (`0,0 °C`) | `10,0..40,0 °C` | `0` (RW) | `1` (`÷10`) | `1` (`0,1 °C`) | `0` | Consigne de température auxiliaire / chrono (non active : `0`) |
| `0059` (`89`) | `1200590000006401900001000100000000` | `0` (`0,0 °C`) | `10,0..40,0 °C` | `0` (RW) | `1` (`÷10`) | `1` (`0,1 °C`) | `0` | Consigne de température auxiliaire / chrono (non active : `0`) |
| **`005A` (`90`)** | `12005a00d2006401900001000100000000` | **`210` (`21,0 °C`)** | **`10,0..40,0 °C`** | **`0` (RW)** | **`1` (`÷10`)** | **`1` (`0,1 °C`)** | `0` | **Consigne principale de température ambiante (`21,0 °C`)** |
| `005B` (`91`) | `12005b0000000000010000000100000000` | `0` | `0..1` | `0` (RW) | `0` | `1` | `0` | Interrupteur / option utilisateur booléenne RW (`0` ou `1`) |
| `FFFF` (`65535`) | `12ffff00c9000000000100000000000000` *(et `00ca` / `202`)* | `201` → `202` (`201–202 °C`) | `0..0` | `1` (RO) | `0` | `0` | `0` | Sonde de température des fumées en °C (alignée sur `b3..b4` de `0310`) |

### 5.3 Plages `0312XXXX` non mappées, en erreur ou non balayées

- **Confirmées explicitement non mappées (`""`) :**
  `0003`, `0005`..`001B`, `003E`..`0043`, `005C`..`005F`, `0100`.
- **Ayant répondu `["ERR","1","4"]` lors des tests :**
  `0048`..`0057`, `0060`..`0063`, `FFFE` (et certains lots lors du scan `001C`..`003B`, `0044`..`0047`).
- **Non encore balayées proprement :**
  `001C`..`003B` (interrompus par `ERR:1:4` / saturations) et `0064`..`00FF` (au-delà de `0063`).

---

## 6. Écriture locale validée (opcode `05`) & isolement cloud

1. **Correspondance appli ↔ registre `0312005A` confirmée :**
   - Une modification de consigne depuis l'application officielle (`21,0 °C` → `20,5 °C`) met immédiatement à jour `0312005A` à `0x00cd` (`205`).
2. **Format d'écriture locale validé (consigne thermostat) :**
   - Lire d'abord l'enregistrement complet de 17 octets via `["2WC","1","0312005A"]`, puis renvoyer le même enregistrement préfixé par l'opcode **`05`** en ne modifiant que les octets `3..4` (`val_hex_4` en dixièmes de °C, big-endian) :
     ```json
     ["2WC","1","0512005a<val_hex_4>006401900001000100000000"]
     ```
   - Exemple testé et confirmé pour **`20,6 °C`** (`206` = `0x00ce`) :
     - Requête : `["2WC","1","0512005a00ce006401900001000100000000"]` (`641,5 ms`)
     - Réponse : `["2WC","1","12005a00ce006401900001000100000000"]`
     - Relectures à `t+2 s` et `t+12 s` : `20,6 °C` persisté, et **confirmé sur la télécommande radio** (résolution `0,1 °C` effective).
3. **Coexistence avec le cloud / l'application officielle :**
   - **Avec Internet actif sur le module :** une écriture locale sur `0312005A` peut être écrasée par la synchronisation du cloud TiEmme (observé lors du premier essai `19,5 °C` revenu ensuite à `21,0 °C`).
   - **Avec Internet bloqué pour le module :** le contrôle local TCP (`192.168.1.101:80`) et la télécommande radio fonctionnent sans aucune interférence ni ré-écrasement ; l'application officielle cloud affiche logiquement « appareil introuvable » puis des valeurs nulles (`0°` / arrêt).

---

## 7. Registres groupe `030E` / `030C81` & validation écriture ventilation (`V1–V6`)

Cross-vérifiés avec la filemap officielle `2ways_SYEVO0000564_000000000001-lasian_eriste.json` du dépôt `pafernanr/homeassistant-4heatlite` et lus directement sur `192.168.1.101:80` le 26/12/2026 :

| Commande | Trame brute lue | Valeur | Plage | Accès | Rôle |
|---|---|---|---|---|---|
| `030C81` | `0c810032040110000000000100c801` | — | — | `RO` | Infos module / état étendu (`INFO81`) |
| `030E016C` | `0e016c00020001000700000001016c0007` | `2` | `1..7` | `RW` | **Puissance de combustion (`P1–P6`, `7`=Auto)** |
| **`030E023F`** | `0e023f00040000000700000001023f0007` | **`4`** | **`0..7`** | **`RW`** | **Ventilation interne / chauffage (`0`=OFF, `1..6`=`V1–V6`, `7`=Auto)** |
| `030E038C` | `0e038c0000fff9000700000001038c0000` | `0` | `-7..+7` | `RW` | Ajustement fin ventilateur (signé int16) |
| `030E0171` | `0e01710006000100060000000101710000` | `6` | `1..6` | `RW` | Nombre de paliers manuels combustion (`P03`) |
| `030E023C` | `0e023c00000000000100000001023c0000` | `0` | `0..1` | `RW` | Chauffage automatique uniquement (`A04`) |
| **`030E02B9`** | `0e02b90001000000010000000102b90000` | **`1`** | **`0..1`** | **`RW`** | **Interrupteur Stand-by (`1`=ON, `0`=OFF — écriture `050e02b9...` validée)** |
| `030E0198` | `0e01980002000000020000000101980000` | `2` | `0..2` | `RW` | **Paramètre `A01` (`0`=Extinction, `1`=Modulation seule, `2`=Modulation + Standby selon `D23`/`D27` + `T43`)** — bascule automatiquement `1 ↔ 2` avec `030E02B9` |
| **`030E0421`** | `0e04210001000000320000000104210000` | **`1` → `0`** | **`0..50`** | **`RW`** | **Paramètre `D23` (TP04) — delta ambiant local (°C) au-dessus de la consigne avant décompte `T43` (`Modulation → Standby`) ; passée à `0 °C` le 29/12/2026 (écriture `050e0421...` validée)** |
| `030E0168` | `0e01680001000000320000000101680000` | `1` | `0..50` | `RW` | **Paramètre `D27` (TP04) — delta ambiant distant (°C) au-dessus de la consigne avant décompte `T43` (`Modulation → Standby`)** |
| `030E01D2` | `0e01d2012c000025800000000101d20000` | `300` | `0..9600` | `RW` | **Paramètre `T43` (TP05) — temporisation (s) en `Modulation` au-dessus de `consigne + D23` avant passage en `Veille` (`300 s` = 5 min)** |
| `030E0231` | `0e02310000000000010100000102310000` | `0` | `0..1` | `RO` | Sélecteur thermostat (`0`=Local/Principal, confirme l'utilisation de `D23`) |

### Validation en direct de l'écriture sur `030E023F` (`V6 → V1 → V4`)

Même format que pour `0312005A` : préfixer l'enregistrement complet de 17 octets par l'opcode **`05`** en ne modifiant que les octets `3..4`. Test séquentiel exécuté le 26/12/2026 (relecture groupée `030E023F` + `03120002` + `0310` à `t+2 s`, confirmé physiquement par l'utilisateur) :

| Consigne | Écho `030E023F` | Relecture (+2 s) | Tension ventilateur (`03120002`) | Fumées (`0310`) | Ambiante |
|---|---|---|---|---|---|
| `V6` | `V6` (`714 ms`) | `V6` (`662 ms`) | **`220 V`** | `157 °C` | `19,8 °C` |
| `V5` | `V5` (`749 ms`) | `V5` (`864 ms`) | **`200 V`** | `157 °C` | `19,8 °C` |
| `V4` | `V4` (`744 ms`) | `V4` (`907 ms`) | **`180 V`** | `157 °C` | `19,9 °C` |
| `V3` | `V3` (`716 ms`) | `V3` (`768 ms`) | **`165 V`** | `158 °C` | `19,9 °C` |
| `V2` | `V2` (`804 ms`) | `V2` (`815 ms`) | **`150 V`** | `160 °C` | `19,9 °C` |
| `V1` | `V1` (`684 ms`) | `V1` (`767 ms`) | **`140 V`** | `160 °C` | `19,9 °C` |
| `V4` | `V4` (`822 ms`) | `V4` (`865 ms`) | `140 V` *(rampe de remontée à +2 s)* | `161 °C` | `20,0 °C` |

> **Note importante — mode `Modulation` (`b5 = 6`) :** lorsque le poêle passe en `Modulation`, la carte mère reprend la main sur la tension du ventilateur ambiant (observée à `140 V` dans `03120002`, y compris avec `030E023F` réglé sur `V4`). L'asservissement logiciel est donc restreint à l'état `Marche` (`b5 = 5`).

### Validation en direct de l'écriture sur `030E0421` (`D23` : `1 °C` → `0 °C`)

Avec `A01 = 2` (`Modulation + Standby`), la logique TiEmme NG01 fait passer le poêle en `Modulation` dès que `ambiante ≥ consigne`, puis en `Veille` (Stand-by) seulement après **`T43` secondes** (`300 s` = 5 min) passées à **`ambiante ≥ consigne + D23`**. Le réglage d'usine `D23 = 1 °C` + `T43 = 300 s` maintenait le poêle en `Modulation` pendant 28 à 45 min avec dépassement ambiant jusqu'à `+2 °C` par inertie.

Même format d'écriture que pour `0312005A` et `030E023F` (opcode `05` + trame de 17 octets avec octets `3..4` modifiés). Test exécuté le 29/12/2026 sur `192.168.1.101:80` :

- Lecture préalable `030E0421` : `0e04210001000000320000000104210000` (`val=1`, `min=0`, `max=50`, `RW`, `787,5 ms`)
- Requête d'écriture : `["2WC","1","050e04210000000000320000000104210000"]`
- Écho : `0e04210000000000320000000104210000` (`val=0`, `863,2 ms`)
- Relecture groupée à `t+2 s` (`030E0421` + `030E01D2` + `030E0198`, `665,0 ms`) : **`D23 = 0 °C`**, **`T43 = 300 s`**, **`A01 = 2`**
- Relecture de persistance à `t+7 s` (`030E0421`, `837,3 ms`) : **`D23 = 0 °C`** (`0e04210000000000320000000104210000`)

---

## 8. Recommandations d'intégration & sécurité

1. **Client TCP :**
   - Ouvrir **une nouvelle connexion TCP par requête** sur `192.168.1.101:80` (timeout lecture ~`4 s`, arrêt immédiat dès réception du `]` final).
   - Limiter les lots `["2WC","N",...]` à **2 à 4 commandes** déjà connues (éviter les lots de 8 et les adresses non mappées).
   - Espacer les requêtes d'au moins **1,5 à 2 s**, et appliquer un backoff de **20 s** en cas de réponse vide ou `["ERR","1","4"]`.
2. **Mode « zéro polling » (programmation horaire pure) :**
   - Pour remplacer uniquement un programmateur 24h de consigne tout en gardant la télécommande radio prioritaire, aucun polling périodique n'est nécessaire : exécuter `0312005A` → `0512005a...` uniquement aux heures programmées.
3. **Sécurité protocole :**
   - Opcode **`03`** = lecture seule ; opcode **`05`** = écriture (toujours relire l'enregistrement `0312XXXX` avant d'écrire via `05`).
   - Ne jamais envoyer de commandes `0309`..`030F` lors du fonctionnement normal.
