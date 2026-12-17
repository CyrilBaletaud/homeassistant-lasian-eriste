# Lasian Eriste — Intégration Home Assistant locale (`2WC`)

Intégration **Home Assistant** 100 % locale (sans cloud, **zéro polling automatique**) pour poêle à granulés **Lasian Eriste** équipé du module Wi-Fi **TiEmme / 4HEAT Lite (`2WC`)**, conçue pour **Home Assistant Green** afin de remplacer le programmateur 24h cloud tout en laissant la priorité à la télécommande radio.

## Fonctionnement (v0.1.0)

- **Aucun polling périodique :** le module Wi-Fi (`192.168.1.101:80`) n'est sollicité qu'à la configuration initiale et aux heures programmées.
- **Programmation horaire intégrée** (activable/désactivable lors de l'ajout) :
  - `06:00` → **`20,0 °C`**
  - `17:00` → **`21,0 °C`**
  - `21:00` → **`18,0 °C`**
- **Service manuel / automatisations :** `lasian_eriste.set_temperature` (consigne de `10,0 °C` à `40,0 °C` par pas de `0,1 °C`), avec relecture de vérification et jusqu'à 3 tentatives automatiques en cas de timeout série (`["ERR","1","4"]`).
- **Capteur passif :** `sensor.lasian_eriste_<ip>_derniere_consigne_appliquee` (`should_poll = False`) affichant la dernière consigne appliquée et l'historique d'exécution.

> **Conseil réseau :** bloquez l'accès Internet (WAN) du module Wi-Fi sur votre routeur/box afin d'éviter que le cloud TiEmme ne ré-écrase vos consignes locales. La télécommande radio du poêle reste pleinement opérationnelle.

## Installation sur Home Assistant Green

### Option 1 : via HACS (recommandé)
1. Ouvrez **HACS** → **Intégrations** → menu `⋮` en haut à droite → **Dépôts personnalisés**.
2. Ajoutez l'URL `https://github.com/CyrilBaletaud/homeassistant-lasian-eriste` avec la catégorie **Intégration**.
3. Installez **Lasian Eriste (Local 2WC)** puis redémarrez Home Assistant.
4. Allez dans **Paramètres → Appareils et services → Ajouter une intégration → Lasian Eriste**, puis renseignez l'IP du poêle (`192.168.1.101`, port `80`).

### Option 2 : installation manuelle
Copiez le dossier `custom_components/lasian_eriste` dans `/config/custom_components/lasian_eriste` sur votre Home Assistant Green, redémarrez Home Assistant, puis ajoutez l'intégration **Lasian Eriste**.

## Tests unitaires

```bash
python3 -m unittest discover -s tests -v
```

## Documentation protocole

- [protocole_2wc_bilan.md](protocole_2wc_bilan.md) : bilan complet des commandes testées, décodage des trames `0310` / `0311` / `0312XXXX`, écriture locale via opcode `05` et contraintes réseau du module.

## Avertissement

Ce projet est issu d'observations expérimentales sur matériel réel et n'est ni affilié ni supporté par Lasian ou TiEmme Elettronica. Utilisez les commandes d'écriture à vos propres risques.
