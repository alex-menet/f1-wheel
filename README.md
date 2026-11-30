# F1 WHEEL : ton iPhone comme volant pour F1 25

L'iPhone envoie direction, pédales et boutons au PC par Wi‑Fi. Le PC les transforme en **manette Xbox 360 virtuelle** que F1 25 reconnaît. En retour, le PC lit la télémétrie du jeu et affiche le tableau de bord (rapport, vitesse, tour, position, ERS, DRS, voyants de régime) sur l'iPhone.

```
iPhone (Safari)  ──Wi‑Fi──▶  serveur.py (PC)  ──▶  manette Xbox virtuelle  ──▶  F1 25
       ▲                          │
       └──── tableau de bord ◀────┘◀── télémétrie UDP (port 20777)
```

## 1. Sur le PC Windows (une seule fois)

1. Installe **Python** depuis python.org. Pendant l'installation, coche **« Add python.exe to PATH »**.
2. Copie le dossier `f1wheel` où tu veux (par exemple sur le Bureau).
3. Double‑clique sur **`lancer.bat`**.
   - La première fois, l'installation de `vgamepad` ouvre l'installeur du pilote **ViGEmBus** : accepte‑le. Redémarre le PC s'il te le demande, puis relance `lancer.bat`.
   - Si le **pare‑feu Windows** pose la question, autorise l'accès sur les **réseaux privés**.
4. La fenêtre affiche deux adresses et un QR code. Laisse‑la ouverte pendant que tu joues.

## 2. Sur l'iPhone (une seule fois)

iOS n'autorise le gyroscope que sur une connexion sécurisée (HTTPS). Le serveur crée donc son propre certificat, qu'il faut installer une fois sur l'iPhone :

1. L'iPhone doit être sur le **même Wi‑Fi** que le PC.
2. Scanne le QR code ou ouvre dans **Safari** l'adresse `http://<IP-du-PC>:8080`.
3. Touche **« Télécharger le certificat »**, puis **Autoriser**.
4. Ouvre **Réglages** > **Profil téléchargé** (tout en haut) > **Installer**.
5. Ouvre **Réglages > Général > Informations > Réglages des certificats** (tout en bas) et active **« F1 Wheel - autorite locale »**.
6. Touche **« Ouvrir le volant »** (`https://<IP-du-PC>:8443`).
7. Recommandé : dans Safari, bouton **Partager > Sur l'écran d'accueil**. L'appli s'ouvre alors en plein écran, comme une vraie appli.

Ensuite, il suffit de lancer `lancer.bat` sur le PC et d'ouvrir l'icône sur l'iPhone.

**Adresse fixe** : le serveur s'annonce sur le Wi‑Fi sous le nom **`https://f1wheel.local:8443`**. Ajoute cette adresse (plutôt que celle avec l'IP) à l'écran d'accueil : elle continue de marcher quand l'IP du PC change (autre Wi‑Fi, box redémarrée…). Certains Wi‑Fi publics bloquent ces adresses `.local` : utilise alors l'adresse IP affichée par le serveur.

**Code d'accès** : la fenêtre du serveur affiche un code à 4 chiffres. L'appli le demande une seule fois sur l'iPhone. Il empêche un autre appareil du même Wi‑Fi de prendre le contrôle de la manette. Il est conservé dans le dossier `certs`.

**Réseaux « publics »** : si Windows classe le Wi‑Fi en « Réseau public », son pare‑feu bloque l'iPhone, et la page charge sans fin.
- Si c'est un réseau de confiance (chez toi, chez des proches), le plus simple est de le passer en privé : Paramètres > Réseau et Internet > Wi‑Fi > nom du réseau > **Réseau privé**.
- Sinon, double‑clique une fois sur `reseaux_publics_autoriser.bat` et accepte la demande administrateur. F1 Wheel marchera alors sur tous les réseaux, protégé par le code d'accès. `reseaux_publics_bloquer.bat` annule.
- Sur un vrai Wi‑Fi public (hôtel, gare, entreprise…), les appareils sont souvent isolés les uns des autres et rien ne passe. Active alors le **Partage de connexion** de l'iPhone et connecte le PC dessus. Windows classe ce réseau en public, d'où l'utilité du script ci‑dessus.

**Démarrage automatique** : double‑clique sur `demarrage_auto_activer.bat`. Le serveur se lancera alors tout seul, dans une fenêtre réduite, à chaque ouverture de session Windows. Pour annuler, utilise `demarrage_auto_desactiver.bat`. Ne lance pas `lancer.bat` en même temps, car les deux se disputeraient les mêmes ports.

## 3. Dans F1 25

**Télémétrie** (pour le tableau de bord) : *Réglages > Télémétrie*
| Réglage | Valeur |
|---|---|
| Télémétrie UDP | Activée |
| Mode diffusion | Désactivé |
| Adresse IP | `127.0.0.1` |
| Port | `20777` |
| Fréquence d'envoi | 20 Hz ou plus |
| Format UDP | **2025** (si le jeu propose 2026, essaie d'abord 2025) |

**Commandes** : le jeu voit une manette Xbox. Conseils :
- Mets la **zone morte de direction à 0** et la linéarité à 0 dans le jeu. C'est l'appli qui s'en charge.
- Active la **boîte automatique**. Avec les deux pouces sur les pédales, passer les rapports à la main est difficile.
- Si un bouton ne fait pas ce que tu veux, ouvre *Réglages > Commandes > Manette*, choisis l'action et appuie sur le bouton de l'iPhone pour l'assigner.

| Bouton iPhone | Manette Xbox | Usage conseillé |
|---|---|---|
| Inclinaison | Stick gauche ↔ | Direction |
| GAZ | Gâchette droite (RT) | Accélérateur |
| FREIN | Gâchette gauche (LT) | Frein |
| + GEAR / − GEAR | A / X | Monter / descendre un rapport |
| DRS | Y | DRS |
| ERS | RB | Dépassement / ERS |
| PIT | LB | Limiteur des stands |
| RADIO | Clic stick droit (RS) | Radio |
| LOOK | B | Regarder derrière |
| REPLAY | Clic stick gauche (LS) | Flashback / au choix |
| MFD | View (BACK) | Écran multifonction |
| ▲ ▼ ◀ ▶ | Croix directionnelle | Navigation dans le MFD |
| PAUSE | Start | Pause |
| CAL | – | Recentre le volant (sur l'iPhone) |

## Utilisation

- Tiens l'iPhone **à l'horizontale, écran face à toi**, comme un volant. À l'ouverture, la position actuelle devient le « tout droit ». Pour recentrer à tout moment : bouton **⟲ CENTRER** en haut, **double-tap sur le tableau de bord**, ou **CAL**.
- **Mode manette** : le bouton **🎮 MANETTE** en haut affiche une manette Xbox (croix, A B X Y, LB/RB, LT/RT, View, Menu) pour naviguer dans les menus. Le volant et les pédales sont alors au neutre. **🏎 VOLANT** permet de revenir au volant, qui se recentre tout seul. Par défaut, la bascule est **automatique** grâce à la télémétrie : écran manette dans les menus et en pause, volant dès que tu roules. Tu peux la passer en manuel dans ⚙︎ > Commandes.
- **Tableau de bord** : touche‑le pour passer à la page 2, qui affiche les écarts avec la voiture devant, derrière et le leader, l'usure et la température des 4 pneus, et le type de gomme avec son âge. Un drapeau jaune ou bleu colore le cadre.
- **Réglages ⚙︎ > Infos** : état de la connexion, de la manette et de la télémétrie, avec la marche à suivre si quelque chose ne marche pas.
- Pas de vibrations : depuis iOS 26.5, Apple bloque les vibrations déclenchées par une page web.
- **Active le verrouillage de rotation de l'iPhone** (Centre de contrôle, icône cadenas). L'appli se dessine alors elle-même à l'horizontale et ne bascule plus quand tu tournes fort. Si l'affichage est à l'envers, change *Réglages ⚙︎ > Haut du téléphone* (à gauche / à droite).
- **Pédales** : un simple appui n'importe où dans la zone = pédale à fond (réglable dans ⚙︎ > Pédales : mode progressif avec 100 % à mi-hauteur).
- **Réglages (⚙︎)** :
  - *Angle de braquage* : de combien tourner le téléphone pour braquer à fond (40° par défaut).
  - *Zone morte* : petits mouvements ignorés autour du centre. Augmente‑la si la voiture gigote en ligne droite.
  - *Progressivité* : rend le centre plus doux pour mieux tenir les lignes droites.
  - *Lissage* : filtre les tremblements, au prix d'un léger retard.
  - *Inverser direction* : si la voiture tourne à l'envers.
  - *Direction « Glisser au centre »* : mode de secours sans gyroscope.
- Sécurité : si la connexion coupe, gaz et frein sont relâchés automatiquement.

## Dépannage

| Problème | Solution |
|---|---|
| « Manette Xbox virtuelle : INDISPONIBLE » | Installe ViGEmBus (relance `lancer.bat`, ou télécharge « ViGEmBus Setup » sur GitHub), puis redémarre le PC. |
| L'iPhone n'arrive pas à se connecter | Même Wi‑Fi ? Pare‑feu Windows : autorise Python sur les réseaux privés. |
| Safari affiche « connexion non privée » | Étape 5 de l'iPhone : active le certificat dans « Réglages des certificats ». |
| Le volant ne réagit pas à l'inclinaison | Ferme Safari complètement, rouvre et touche **Autoriser** pour l'accès aux mouvements. |
| Tableau de bord vide (« N », « PAS DE TÉLÉMÉTRIE ») | Regarde ⚙︎ > Infos et la fenêtre du serveur, qui affiche « premières données reçues » dès que le jeu envoie quelque chose. Ensuite : Télémétrie UDP activée, IP `127.0.0.1`, port `20777`, format 2025. Les données n'arrivent qu'une fois en piste. |
| Entrées en double / bizarres | Dans Steam : clic droit sur F1 25 > Propriétés > Manette > désactive Steam Input. |
