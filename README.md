# Lasian Eriste — Intégration Home Assistant locale (`2WC`)

Intégration **Home Assistant** 100 % locale (sans cloud, **zéro polling automatique**) pour poêle à granulés **Lasian Eriste** équipé du module Wi-Fi **TiEmme / 4HEAT Lite (`2WC`)**, conçue pour **Home Assistant Green** afin de remplacer le programmateur 24h cloud tout en laissant la priorité à la télécommande radio.

## Fonctionnement (`v0.2.0`)

- **Aucun polling périodique :** le module Wi-Fi (`192.168.1.101:80`) n'est sollicité qu'à l'ajout initial, aux heures programmées, ou lors d'un appui sur le bouton *Lire le poêle maintenant*.
- **3 créneaux réglables directement depuis le GUI Home Assistant** (sauvegardés automatiquement dans la configuration de l'intégration) :
  - **Matin :** `time` (`06:00` par défaut) + `number` (`20,0 °C` par défaut)
  - **Soir :** `time` (`17:00` par défaut) + `number` (`21,0 °C` par défaut)
  - **Nuit :** `time` (`21:00` par défaut) + `number` (`18,0 °C` par défaut)
- **Contrôles supplémentaires :**
  - `switch` **Programmation active** (mettre le planning en pause ou le réactiver)
  - `button` **Lire le poêle maintenant** (lecture ponctuelle `0310` + `0312005A`)
  - Service `lasian_eriste.set_temperature` (`10,0 °C` à `40,0 °C` par pas de `0,1 °C`, avec relecture de vérification et jusqu'à 3 tentatives automatiques en cas de timeout série `["ERR","1","4"]`)
- **4 capteurs passifs (`should_poll = False`) :**
  - *Dernière consigne appliquée*, *Prochain créneau*, *Température ambiante*, *État du poêle* (`Arrêt`, `Marche`, `Modulation`, `Extinction`, `Veille`).

> **Conseil réseau :** bloquez l'accès Internet (WAN) du module Wi-Fi sur votre routeur/box afin d'éviter que le cloud TiEmme ne ré-écrase vos consignes locales. La télécommande radio du poêle reste pleinement opérationnelle.  
> Si vous faisiez tourner le script PC de test (`scripts/local_scheduler.py` dans `screen`), pensez à l'arrêter avant d'activer la programmation sur votre Home Assistant Green.

## Installation sur Home Assistant Green

### Option 1 : via HACS (recommandé)
1. Ouvrez **HACS** → **Intégrations** → menu `⋮` en haut à droite → **Dépôts personnalisés**.
2. Ajoutez l'URL `https://github.com/CyrilBaletaud/homeassistant-lasian-eriste` avec la catégorie **Intégration**.
3. Installez **Lasian Eriste (Local 2WC)** puis redémarrez Home Assistant.
4. Allez dans **Paramètres → Appareils et services → Ajouter une intégration → Lasian Eriste**, puis renseignez l'IP du poêle (`192.168.1.101`, port `80`).

### Option 2 : installation manuelle
Copiez le dossier `custom_components/lasian_eriste` dans `/config/custom_components/lasian_eriste` sur votre Home Assistant Green, redémarrez Home Assistant, puis ajoutez l'intégration **Lasian Eriste**.

## Exemple de carte Lovelace (GUI prête à coller)

Dans un tableau de bord Home Assistant (**Modifier le tableau de bord → Ajouter une carte → Manuel**), collez le YAML ci-dessous *(adaptez les `entity_id` si votre adresse IP est différente de `192_168_1_101`)* :

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Poêle Lasian Eriste — État (à la demande)
    show_header_toggle: false
    entities:
      - entity: sensor.lasian_eriste_192_168_1_101_etat_du_poele
      - entity: sensor.lasian_eriste_192_168_1_101_temperature_ambiante
      - entity: sensor.lasian_eriste_192_168_1_101_derniere_consigne_appliquee
      - entity: sensor.lasian_eriste_192_168_1_101_prochain_creneau
      - entity: button.lasian_eriste_192_168_1_101_lire_le_poele_maintenant
  - type: entities
    title: Programmation horaire (zéro polling)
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

## Tests unitaires

```bash
python3 -m unittest discover -s tests -v
```

## Documentation protocole

- [protocole_2wc_bilan.md](protocole_2wc_bilan.md) : bilan complet des commandes testées, décodage des trames `0310` / `0311` / `0312XXXX`, écriture locale via opcode `05` et contraintes réseau du module.

## Avertissement

Ce projet est issu d'observations expérimentales sur matériel réel et n'est ni affilié ni supporté par Lasian ou TiEmme Elettronica. Utilisez les commandes d'écriture à vos propres risques.
