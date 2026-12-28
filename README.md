# Lasian Eriste — Intégration Home Assistant locale (`2WC`)

[![Validate](https://github.com/CyrilBaletaud/homeassistant-lasian-eriste/actions/workflows/validate.yaml/badge.svg)](https://github.com/CyrilBaletaud/homeassistant-lasian-eriste/actions/workflows/validate.yaml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Licence MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Intégration **Home Assistant** 100 % locale (sans cloud) pour poêle à granulés **Lasian Eriste** équipé du module Wi-Fi **TiEmme / 4HEAT Lite (`2WC`)**, compatible avec toute installation Home Assistant (`≥ 2024.7`, testée au quotidien sur Home Assistant Green). Elle remplace le programmateur 24h cloud et pilote la ventilation interne selon la température des fumées tout en laissant la priorité à la télécommande radio sur la consigne de température.

<p align="center">
  <img src="docs/lasian-eriste-card.png" alt="Carte Lovelace Lasian Eriste" width="460">
</p>

## Compatibilité

- **Poêle testé :** Lasian Eriste équipé du module Wi-Fi **TiEmme / 4HEAT Lite** (protocole local `2WC` en TCP brut sur le port `80`).
- **Autres modèles TiEmme / 4HEAT Lite (`2WC`) :** cette intégration s'appuie sur le protocole `2WC` (distinct de l'ancien protocole 4Heat `SEL`/`SEC`). Si vous possédez un autre poêle équipé de ce module, n'hésitez pas à [ouvrir une issue GitHub](https://github.com/CyrilBaletaud/homeassistant-lasian-eriste/issues) pour partager vos retours de compatibilité.
- **Home Assistant :** `2024.7.0` ou supérieur (OS, Container, Supervised, Core ; testée sur Home Assistant Green).
- **Langue :** flux de configuration traduit en français et en anglais ; noms d'entités et carte Lovelace actuellement en français.

## Fonctionnement (`v0.5.5`)

- **Carte Lovelace dédiée `lasian-eriste-card` embarquée et auto-enregistrée :** rien à installer côté HACS Frontend — la carte apparaît directement dans **Ajouter une carte → Lasian Eriste — Poêle à granulés** (flamme animée, badge d'heure du dernier relevé, consigne `− / +`, barre thermique des fumées avec paliers `V2–V6`, boutons directs `V0`–`V6` / `Auto` verrouillés en mode *Piloté par les fumées*, 4 pilules de mode `Stand-by`, `Asservissement`, `Suivi`, `Planning` en grille 2×2 et tiroir dépliable *Programmation horaire*, compatible thème clair/sombre et mobile).

- **Programmation horaire locale (zéro écriture hors créneau) :** 3 créneaux réglables directement depuis le GUI Home Assistant (sauvegardés automatiquement dans la configuration de l'intégration) :
  - **Matin :** `time` (`06:00` par défaut) + `number` (`20,0 °C` par défaut)
  - **Soir :** `time` (`17:00` par défaut) + `number` (`21,0 °C` par défaut)
  - **Nuit :** `time` (`21:00` par défaut) + `number` (`18,0 °C` par défaut)
- **Suivi adaptatif en lecture seule (`switch` *Suivi temps réel*, activé par défaut) :**
  - Un seul lot groupé `["2WC","4","0310","0312005A","030E023F","030E02B9"]` toutes les **`60 s`** en chauffe / allumage / modulation / extinction, et toutes les **`5 min`** en veille / arrêt (`0`, `11`), avec une première lecture **`5 s`** après le démarrage de Home Assistant.
  - Désactivable d'un clic pour revenir à un mode 100 % zéro polling.
- **Ventilation interne (`030E023F`) et asservissement fumées → `V` :**
  - `select` **Ventilation** (`V0`, `V1`, `V2`, `V3`, `V4`, `V5`, `V6`, `Auto`) pour piloter directement le ventilateur ambiant (verrouillé en lecture seule sur la carte quand *Asservissement* est actif).
  - `switch` **Asservissement ventilation** (désactivé par défaut pour ne rien modifier sans votre accord) : actif uniquement en `Marche` (`5`) — en `Modulation` (`6`), la carte mère reprend la main sur le ventilateur — avec **hystérésis de `6 °C`** à la baisse et **temporisation minimale de `3 min`** entre deux changements (dérogation immédiate à `≥ 190 °C`). Hors `Marche` (dès `Modulation`, puis `Extinction`, `Veille`, `Arrêt` et phases d'allumage/stabilisation, hors `Sécurité`/`Défaut`), la ventilation est automatiquement pré-positionnée à `V1` (sans bloquer la temporisation du cycle suivant) afin d'éviter un redémarrage à `V4`/`V5` :
    - `< 125 °C` → `V1`
    - `125 – 144 °C` → `V2`
    - `145 – 159 °C` → `V3`
    - `160 – 174 °C` → `V4`
    - `175 – 189 °C` → `V5`
    - `≥ 190 °C` → `V6`
- **Autres contrôles et services :**
  - `switch` **Stand-by** (`030E02B9` : ON = `Modulation + Standby` / extinction à consigne dépassée ; OFF = `Modulation` continue)
  - `switch` **Programmation active** (mettre le planning en pause ou le réactiver)
  - `button` **Lire le poêle maintenant** (lecture ponctuelle `0310` + `0312005A` + `030E023F` + `030E02B9`)
  - Service `lasian_eriste.set_temperature` (`10,0 °C` à `40,0 °C` par pas de `0,1 °C`, avec relecture de vérification et jusqu'à 3 tentatives automatiques)
  - Service `lasian_eriste.set_fan_level` (`0` à `6` pour `V0–V6`, ou `7` pour `Auto`, avec relecture de vérification)
- **5 capteurs passifs (`should_poll = False`) :**
  - *Dernière consigne appliquée*, *Prochain créneau*, *Température ambiante*, *Température fumées* (avec attributs de diagnostic `fan_auto_enabled`, `fan_auto_status`, `polling_enabled`, `poll_interval_s`), *État du poêle* (`Arrêt`, `Contrôle initial`, `Allumage`, `Stabilisation`, `Reprise allumage`, `Marche`, `Modulation`, `Extinction`, `Sécurité`, `Défaut`, `Veille`).

> **Conseil réseau :** bloquez l'accès Internet (WAN) du module Wi-Fi sur votre routeur/box afin d'éviter que le cloud TiEmme ne ré-écrase vos consignes locales. La télécommande radio du poêle reste pleinement opérationnelle.

## Installation

### Option 1 : via HACS (recommandé)

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CyrilBaletaud&repository=homeassistant-lasian-eriste&category=integration)

1. Cliquez sur le bouton ci-dessus, ou ouvrez **HACS** → **Intégrations** → menu `⋮` en haut à droite → **Dépôts personnalisés** et ajoutez l'URL `https://github.com/CyrilBaletaud/homeassistant-lasian-eriste` avec la catégorie **Intégration**.
2. Installez **Lasian Eriste (Local 2WC)** puis redémarrez Home Assistant.
3. Allez dans **Paramètres → Appareils et services → Ajouter une intégration → Lasian Eriste**, puis renseignez l'IP du poêle (ex. `192.168.1.101`, port `80`).

### Option 2 : installation manuelle
Copiez le dossier `custom_components/lasian_eriste` dans `/config/custom_components/lasian_eriste` de votre instance Home Assistant, redémarrez Home Assistant, puis ajoutez l'intégration **Lasian Eriste**.

## Carte Lovelace dédiée (`lasian-eriste-card`)

Après redémarrage de Home Assistant, la carte est servie automatiquement depuis `/lasian_eriste_frontend/lasian-eriste-card.js`.

- **Via l'interface graphique :** *Modifier le tableau de bord → Ajouter une carte →* recherchez **Lasian Eriste — Poêle à granulés**. L'éditeur visuel détecte automatiquement le préfixe de vos entités.
- **Via YAML minimal** *(exemple avec sonde externe optionnelle)* :

```yaml
type: custom:lasian-eriste-card
title: Poêle Lasian Eriste
prefix: lasian_eriste_192_168_1_101 # exemple basé sur l'IP du poêle
external_temp_entity: sensor.sonoff_snzb_02d_temperature # optionnel
show_schedule: false
```

<details>
<summary>Alternative 100 % native (cartes YAML standards sans composant custom)</summary>

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Poêle Lasian Eriste — État & Ventilation
    show_header_toggle: false
    entities:
      - entity: sensor.lasian_eriste_192_168_1_101_etat_du_poele
      - entity: sensor.lasian_eriste_192_168_1_101_temperature_ambiante
      - entity: sensor.lasian_eriste_192_168_1_101_temperature_fumees
      - entity: sensor.lasian_eriste_192_168_1_101_derniere_consigne_appliquee
      - entity: sensor.lasian_eriste_192_168_1_101_prochain_creneau
      - entity: select.lasian_eriste_192_168_1_101_ventilation
      - entity: switch.lasian_eriste_192_168_1_101_stand_by
      - entity: switch.lasian_eriste_192_168_1_101_suivi_temps_reel
      - entity: switch.lasian_eriste_192_168_1_101_asservissement_ventilation
      - entity: button.lasian_eriste_192_168_1_101_lire_le_poele_maintenant
  - type: entities
    title: Programmation horaire (température)
    show_header_toggle: false
    entities:
      - entity: switch.lasian_eriste_192_168_1_101_programmation_active
      - type: section
        label: Matin
      - entity: time.lasian_eriste_192_168_1_101_heure_matin
      - entity: number.lasian_eriste_192_168_1_101_consigne_matin
      - type: section
        label: Soir
      - entity: time.lasian_eriste_192_168_1_101_heure_soir
      - entity: number.lasian_eriste_192_168_1_101_consigne_soir
      - type: section
        label: Nuit
      - entity: time.lasian_eriste_192_168_1_101_heure_nuit
      - entity: number.lasian_eriste_192_168_1_101_consigne_nuit
```

</details>

## Tests unitaires

```bash
python3 -m unittest discover -s tests -v
```

## Documentation protocole

- [protocole_2wc_bilan.md](protocole_2wc_bilan.md) : bilan complet des commandes testées, décodage des trames `0310` / `0311` / `0312XXXX`, écriture locale via opcode `05` et contraintes réseau du module.

## Avertissement

Ce projet est issu d'observations expérimentales sur matériel réel et n'est ni affilié ni supporté par Lasian ou TiEmme Elettronica. Utilisez les commandes d'écriture à vos propres risques.

## Licence

Ce projet est distribué sous licence [MIT](LICENSE).
