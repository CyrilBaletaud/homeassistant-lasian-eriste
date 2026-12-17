# Lasian Eriste — Contrôle local `2WC` & Home Assistant

Documentation du protocole local **`2WC`** (*TiEmme / 4HEAT Lite*) utilisé par le module Wi-Fi du poêle à granulés **Lasian Eriste**, avec l'objectif de construire une intégration **Home Assistant** 100 % locale (sans cloud, compatible Home Assistant Green) pour remplacer le programmateur 24h cloud.

## État du projet

- [x] Rétro-ingénierie en lecture seule du port TCP `80` (protocole `2WC`)
- [x] Identification des trames temps réel (`0310`), version (`0311`) et registres (`0312XXXX`)
- [x] Validation du contrôle local en écriture de la consigne (`0312005A` / opcode `05`) et vérification de persistance sans accès cloud
- [ ] Intégration custom Home Assistant (`custom_components/lasian_eriste`) sans polling imposé pour le pilotage horaire de la consigne

## Documentation

- [protocole_2wc_bilan.md](protocole_2wc_bilan.md) : bilan complet des commandes testées, décodage des trames `0310` / `0311` / `0312XXXX`, écriture locale via opcode `05` et contraintes réseau du module.

## Avertissement

Ce projet est issu d'observations expérimentales sur matériel réel et n'est ni affilié ni supporté par Lasian ou TiEmme Elettronica. Utilisez les commandes d'écriture à vos propres risques et privilégiez toujours des tests en lecture seule (`03`) avant toute modification.
