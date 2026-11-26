"""Simulated SONELGAZ 3303 conversations (Darija / French code-switching).

Used by the mock STT engine until the trained ASR model is deployed. Each script
is a list of (speaker, text) turns.
"""

SCRIPTS: list[list[tuple[str, str]]] = [
    # Billing dispute — unsatisfied
    [
        ("agent", "سونلغاز 3303، السلام عليكم، معاك أمينة، كيفاش نقدر نعاونك؟"),
        ("customer", "وعليكم السلام، عندي problème مع la facture تاع هاد الترimestre، جاتني 14 000 دينار، c'est pas normal خلاص."),
        ("agent", "نفهمك سيدي، عطيني من فضلك le numéro de référence اللي كاين فوق la facture."),
        ("customer", "هو 0 4 1 7 2 2 9 8 3. أنا ساكن وحدي، ما نخدمش le chauffage électrique، كيفاش تجيني هاد la somme؟"),
        ("agent", "شفت le dossier ديالك، l'index تاع le compteur كان estimé، ماشي relevé réel. ممكن يكون هنا le problème."),
        ("customer", "estimé؟ يعني راكم تحسبو بلا ما تجيو تشوفو le compteur؟ هادي ثالث مرة يصرالي هكا."),
        ("agent", "راني نفتح لك une réclamation باش يجي un agent يدير relevé réel، وبعدها نعاودو نحسبو la facture."),
        ("customer", "وقتاش يجي؟ وأنا لازم نخلص ولا لا؟ ما نحبش يقطعولي le courant."),
        ("agent", "في خلال 10 jours ouvrables. ما تخلصش دروك، la réclamation توقف la procédure de coupure."),
        ("customer", "واخا، بصح إذا ما جاش، راني نروح l'agence commerciale ونشكي. صحيت."),
    ],
    # Power outage — angry, urgent
    [
        ("agent", "سونلغاز 3303، صباح الخير، معاك كريم."),
        ("customer", "صباح النور، الضو مقطوع عندنا من البارح في الليل، كامل الحومة، cité 500 logements في باب الزوار."),
        ("agent", "سامحنا على le désagrément. عطيني l'adresse exacte من فضلك."),
        ("customer", "Bâtiment 12، cité 500 logements. خويا عندنا ناس كبار و un malade تاع l'oxygène في الدار، c'est urgent!"),
        ("agent", "فهمتك. كاين une panne sur le transformateur تاع le quartier، les équipes راهم sur place من الصباح."),
        ("customer", "من الصباح؟ وعلاه حتى واحد ما قالنا؟ ما كاين حتى information، حتى SMS."),
        ("agent", "عندك الحق، راني نسجل le cas تاع le malade كـ priorité ونبعث l'information للفرقة."),
        ("customer", "شحال باش يرجع؟ الثلاجة راهي خسرت كامل، الماكلة فسدت."),
        ("agent", "l'estimation تاع le rétablissement قبل الساعة 4 تاع لعشية. تقدر تدير une demande d'indemnisation للأجهزة."),
        ("customer", "إن شاء الله، بصح هادي ماشي خدمة. نستناو."),
    ],
    # New connection request — neutral
    [
        ("agent", "Sonelgaz 3303 bonjour, Yasmine à l'appareil, comment puis-je vous aider ?"),
        ("customer", "Bonjour madame, je voudrais faire un nouveau branchement électrique pour une maison neuve à Boumerdès."),
        ("agent", "Très bien. Vous avez déjà le certificat de conformité et le permis de construire ?"),
        ("customer", "إيه، عندي le permis. بصح le certificat de conformité ما زال، واش لازم؟"),
        ("agent", "Oui, c'est obligatoire. لازم تجيب le certificat de conformité ونسخة من la pièce d'identité."),
        ("customer", "D'accord. Et les frais, ça coûte combien à peu près ?"),
        ("agent", "Ça dépend de la puissance demandée et de la distance du réseau. يجي un technicien يدير le devis."),
        ("customer", "واخا، ونروح لأنهي agence ؟"),
        ("agent", "L'agence commerciale de Boumerdès centre, du dimanche au jeudi, de 8h à 16h."),
        ("customer", "Merci beaucoup, bonne journée."),
    ],
    # Meter malfunction — unsatisfied, follow-up
    [
        ("agent", "سونلغاز 3303، مساء الخير، معاك سمير."),
        ("customer", "مساء النور. le compteur تاعي راهو يدور حتى كي نطفي كلش، الـ disjoncteur طافي وهو يحسب."),
        ("agent", "هادي حاجة مهمة. واش جربت تطفي le disjoncteur général وتشوف l'affichage؟"),
        ("customer", "إيه درتها، و l'affichage ما زال يزيد. Je pense que le compteur est défectueux."),
        ("agent", "راني نسجل une demande de vérification du compteur، يجي un technicien يديرلو un test."),
        ("customer", "ولي خلصتو زايد؟ شكون يرجعهولي؟"),
        ("agent", "إذا le test يبين بلي le compteur défectueux، يديرولك une régularisation sur la prochaine facture."),
        ("customer", "Régularisation... à chaque fois c'est la même réponse. شحال يطول le test؟"),
        ("agent", "عادة بين 7 و 15 jours."),
        ("customer", "مليح، نستنى. بصح راني نسجل le numéro تاع la réclamation."),
    ],
    # Gas smell — critical safety
    [
        ("agent", "سونلغاز 3303، معاك نسرين، تفضل."),
        ("customer", "مدام، كاين ريحة تاع الغاز قوية في l'escalier تاع العمارة، ça sent très fort!"),
        ("agent", "ما تشعلوش الضو ولا حتى حاجة électrique. حلو les fenêtres وخرجو من العمارة دوك."),
        ("customer", "واخا، راني نخرج les enfants. L'adresse: rue Didouche Mourad، numéro 45، Alger centre."),
        ("agent", "سجلت l'adresse. راني نبعث l'équipe d'intervention gaz en urgence، يوصلو في أقل من 30 minutes."),
        ("customer", "نقطعو le compteur تاع الغاز؟"),
        ("agent", "إذا تقدر توصل للـ vanne بلا خطر، سكرها. ما تستعملوش التيليفون قدام la fuite."),
        ("customer", "C'est fait, سكرتها. راني برا دوك."),
        ("agent", "مليح بزاف، درت le bon geste. l'équipe جاية، ابقاو بعاد على العمارة."),
        ("customer", "يعطيك الصحة مدام، merci beaucoup."),
    ],
    # Online payment — resolved, satisfied
    [
        ("agent", "Sonelgaz 3303, bonjour, Rafik à l'appareil."),
        ("customer", "Bonjour, j'ai payé ma facture par la carte Edahabia sur le site، والفلوس تنحاو بصح la facture مازالها impayée."),
        ("agent", "Je comprends. Vous avez le numéro de transaction ?"),
        ("customer", "Oui, c'est le 7 7 3 4 0 9 1, payé le 3 novembre."),
        ("agent", "شفتها، le paiement راهو مسجل، بصح la synchronisation مع le système commercial تعطلت يومين."),
        ("customer", "آه، يعني ما نخلصش مرة أخرى؟"),
        ("agent", "Non, surtout pas. La facture راح تبان payée في 48 heures، وتقدر تشوف le reçu dans votre espace client."),
        ("customer", "Ah d'accord, parfait. كنت خايف يقطعولي le courant."),
        ("agent", "Aucun risque, راني زدت une note sur votre dossier."),
        ("customer", "Merci beaucoup, vous m'avez rassuré. Bonne journée!"),
    ],
    # Tariff information — satisfied
    [
        ("agent", "سونلغاز 3303، السلام عليكم، معاك ليلى."),
        ("customer", "وعليكم السلام، حبيت نسقسي على les tranches تاع la tarification، علاه la facture تاع الصيف غالية؟"),
        ("agent", "في الصيف، الكليماتيزور يزيد la consommation، وكي تفوت الـ seuil تاع la première tranche، le prix du kWh يطلع."),
        ("customer", "آه هكا، يعني كي نقص شوية نبقى في la tranche الأولى؟"),
        ("agent", "بالضبط. ونصحك تدير le climatiseur على 24 درجة، ça réduit beaucoup la consommation."),
        ("customer", "Et le paiement par tranches, c'est possible ?"),
        ("agent", "Oui، تقدر تطلب un échéancier في l'agence commerciale إذا la facture كبيرة."),
        ("customer", "Très bien، معلومات مليحة بزاف، يعطيك الصحة."),
        ("agent", "بلا مزية، واش كاين حاجة أخرى؟"),
        ("customer", "لا، صحيت، bonne soirée."),
    ],
    # Voltage surge damaged appliances — escalated
    [
        ("agent", "سونلغاز 3303، مساء الخير، معاك وليد."),
        ("customer", "مساء الخير. البارح صرات une surtension، تحرقلي le frigo و la télé و le routeur."),
        ("agent", "سامحنا. واش الجيران تاعك تاني صرالهم هكا؟"),
        ("customer", "Oui، نص الحومة. كانت une coupure ومن بعد رجع le courant بقوة. C'est votre responsabilité!"),
        ("agent", "عندك الحق تدير un dossier d'indemnisation. لازم les factures تاع الأجهزة و un rapport تاع un réparateur."),
        ("customer", "وشحال يطول هاد le dossier؟ La dernière fois ça a pris six mois et rien."),
        ("agent", "راني نحول le dossier ديالك مباشرة للـ service juridique et le responsable d'agence باش يتبعوه."),
        ("customer", "إذا ما خلصونيش، راني رايح للـ justice. ما نسكتش هاد المرة."),
        ("agent", "نفهمك، راني سجلت la réclamation كـ prioritaire، ويعيطلك le responsable في 72 heures."),
        ("customer", "نستنى، بصح هادي آخر مرة نعيط."),
    ],
]
