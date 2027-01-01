"""Name rules: which colors.tsv row a page part belongs to. Page names are Terminologia Anatomica English terms
(Z-Anatomy), lower case with underscores. First rule that matches in its layer wins. Python and JS regex agree on
everything used here (no lookbehind, no named groups); colors.js reads the same patterns from colors.tsv."""
R = {}
R['parts'] = [  # bones
    ('tooth', r'tooth|teeth|incisor|canine_|molar|premolar'),
    ('bone', r'.'),
]
R['joints'] = [
    ('disc', r'intervertebral_disc|^disc|_disc|nucleus_pulposus|anulus_fibrosus|articular_disc'),
    ('cartilage', r'cartilage|meniscus|labrum|symphysis|synchondrosis|epiphyseal'),
    ('ligament', r'.'),
]
FOOT = r'foot|toe|hallucis|fibularis|peroneus|tibialis|plantar|calcane|gastrocnemius|soleus|plantaris|popliteus|digitorum_(longus|brevis)|lumbrical_of_foot|quadratus_plantae'
R['muscles'] = [
    ('tendon', r'tendon|aponeuros|fascia|sheath|bursa|bursae|retinaculum|raphe|linea_alba|septum|ligament|synovial|trochlea|membrane|pulley|sling|arcade|annulus|fossa|canal|ring|tract|arch|iliotibial'),
    ('muscle-floor', r'pubo-?analis|levator_ani|coccygeus|sphincter|perineal|bulbospongiosus|ischiocavernosus|pubococcygeus|puborectalis|iliococcygeus|pubovaginalis|levator_prostatae|urethrae|compressor'),
    ('muscle-head', r'bucinator|tarsus|nasolabialis|occipitalis|temporoparietalis|(superior|inferior|medial|lateral)_rectus|masseter|temporalis|pterygoid|orbicularis|buccinator|zygomaticus|risorius|levator_labii|levator_anguli|depressor_(anguli|labii|septi|supercilii)|mentalis|frontalis|occipitofrontalis|epicranial|auricular|procerus|nasalis|corrugator|incisivus|transversus_menti|palpebrae|rectus_(superior|inferior|medial|lateral)|oblique_of_eyeball|(superior|inferior)_oblique|eyeball|tongue|genioglossus|hyoglossus|styloglossus|palatoglossus|palatopharyngeus|levator_veli|tensor_veli|tensor_tympani|stapedius|uvulae|salpingopharyngeus|longitudinalis_(superior|inferior)|verticalis|transversus_linguae|palatini|stylopharyngeus|constrictor|ciliary|dilator_pupillae|sphincter_pupillae'),
    ('muscle-neck', r'obliquus_(inferior|superior)_capitis|rectus_(anterior|posterior)|scalenus|sternocleidomastoid|scalene|digastric|mylohyoid|hyoid|omohyoid|sternohyoid|sternothyroid|thyrohyoid|longus_(colli|capitis)|splenius|stylohyoid|geniohyoid|platysma|cricothyroid|cricoarytenoid|arytenoid|thyroarytenoid|vocalis|thyroepiglottic|cricopharyngeus|rectus_capitis|obliquus_capitis|semispinalis_capitis|suboccipital|interspinales_cervicis|intertransversarii_(anteriores|posteriores)_cervicis'),
    ('muscle-back', r'trapezius|latissimus|rhomboid|erector|spinalis|longissimus|iliocostalis|multifidus|semispinalis|interspinales|intertransversarii|levator_scapulae|serratus_posterior|quadratus_lumborum|rotatores|transversospinalis|thoracolumbar'),
    ('muscle-chest', r'levatores_|pectoralis|serratus_anterior|intercostal|subclavius|transversus_thoracis|diaphragm|levator(es)?_costarum|subcostal'),
    ('muscle-abdomen', r'abdominal_oblique|rectus_abdominis|abdominis|obliquus_(externus|internus)|oblique_(external|internal)|external_oblique|internal_oblique|pyramidalis|cremaster|transversalis|rectus_sheath'),
    ('muscle-leg', FOOT),
    ('muscle-hip', r'gluteus|piriformis|obturator|gemellus|iliacus|psoas|iliopsoas|quadratus_femoris|tensor_fasciae'),
    ('muscle-thigh', r'quadriceps|rectus_femoris|vastus|sartorius|gracilis|adductor|pectineus|biceps_femoris|semitendinosus|semimembranosus|articularis_genu|hamstring|femoris'),
    ('muscle-forearm', r'carpi|digitorum|pollicis|digiti_minimi|brachioradialis|pronator|supinator|indicis|palmaris|lumbrical|interosse|opponens|thenar|hypothenar|palmar|abductor_digiti|manus|of_hand|metacarp'),
    ('muscle-arm', r'deltoid|brachii|brachialis|coracobrachialis|supraspinatus|infraspinatus|teres_(major|minor)|subscapularis|anconeus|rotator_cuff'),
    ('muscle', r'.'),
]
R['organs'] = [
    ('lymph-node', r'node|tonsil|lymph|adenoid'),
    ('endocrine', r'thyroid|parathyroid|pituitary|hypophysis|pineal|suprarenal|adrenal'),
    ('lung-lobe', r'(superior|middle|inferior)_lobe_of_lung|^lung|_lung$|lung_(left|right)'),
    ('airway', r'bronch|trachea|larynx|epiglottis|nasal|pharynx|laryn|glottis|vocal|sinus|nasopharynx|oropharynx|laryngopharynx|conchae'),
    ('pleura', r'pleura|pleural'),
    ('heart', r'heart|atrium|ventricle|pericard|cardiac|valve|myocard|endocard'),
    ('liver', r'liver|hepatic|segment_of_liver'),
    ('gallbladder', r'gallbladder|bile_duct|cystic|biliary'),
    ('pancreas', r'pancrea'),
    ('stomach', r'stomach|pylor|gastric|cardia|fundus'),
    ('esophagus', r'oesophag|esophag'),
    ('small-bowel', r'jejunum|duodenum|ileum|small_intestine|ampulla'),
    ('colon', r'colon|appendix|taenia|caecum|cecum|rectum|anal|haustr|ileocaecal'),
    ('kidney', r'kidney|renal|nephr'),
    ('ureter', r'ureter'),
    ('bladder', r'bladder|vesical'),
    ('urethra', r'urethra'),
    ('reproductive', r'penis|prostate|seminal|ductus_deferens|epididymis|testis|ejaculatory|corpus_(spongiosum|cavernosum)|glans|uter|ovar|vagin|fallopian|tube_of|scrotum|spermatic|vulva|clitoris|labium|cervix'),
    ('spleen', r'spleen|splenic'),
    ('thymus', r'thymus'),
    ('salivary', r'gland|salivary|parotid|submandibular|sublingual|duct$|_duct'),
    ('mouth', r'tongue|gingiva|palate|uvula|lip|cheek|mouth|oral|teeth|mucosa_of_nasal'),
    ('peritoneum', r'omentum|mesocolon|meso|peritone|mesentery|fascia|ligament|fold'),
    ('organ', r'.'),
]
R['vessels'] = [
    ('vein', r'vein|venous|vena|sinus|venule|plexus_venosus|azygos|hemiazygos|portal'),
    ('lymph-vessel', r'lymph|thoracic_duct|trunk_of_lymph|duct'),
    ('artery', r'.'),
]
R['nerves'] = [
    ('brain-ventricle', r'ventricle|aqueduct|cistern|choroid_plexus|cerebrospinal'),
    ('brain-deep', r'caudate|lentiform|putamen|globus|thalam|subthalam|hypothalam'),
    ('cord', r'spinal_cord|horn_of_spinal|funiculus|spinal_canal|central_canal|white_matter_of_spinal|grey_matter_of_spinal|conus_medullaris|filum_terminale|substance_of_spinal|fasciculus_(proprius|cuneatus|gracilis)|cuneate|gracile|lateral_intermediate|intermediolateral|intermediomedial|nucleus_proprius|spinal_reticular|posterolateral_tract|spinothalamic|spinocerebellar|corticospinal|reticulospinal|vestibulospinal|rubrospinal|tectospinal|spinotectal|tract'),
    ('brain-brainstem', r'medulla|pons|midbrain|mesencephalon|brainstem|brain_stem|olive|pyramid|colliculus|cerebral_peduncle|tegment|substantia_nigra|red_nucleus|nucleus_ambiguus|solitary|nucleus_of_|_nucleus|salivatory|raphe|reticular_formation|locus'),
    ('nerve', r'nerve|chorda|ganglion|plexus|(^|_)root_of|rami|ramus|(^|_)trunk|(^|_)cord_of|chiasm|optic_tract'),
    ('eye-ear', r'eyeball|cornea|iris|lens|sclera|retina|chamber|vitreous|choroid|ciliary|eyelid|lacrimal|(^|_)ear(_|$)|cochlea|tympan|ossicle|malleus|incus|stapes|semicircular|vestibule|labyrinth|auditory_tube|optic_disc|conjunctiva|macula'),
    ('brain-ventricle', r'ventricle|aqueduct|cistern|choroid_plexus|cerebrospinal'),
    ('brain-meninges', r'dura|arachnoid|pia_mater|meninge|falx|tentorium|dural|sagittal_sinus'),
    ('brain-cerebellum', r'cerebell|vermis|flocculus|dentate_nucleus|folium|lingula'),
    ('brain-limbic', r'hippocamp|amygdal|cingulate|fornix|parahippocamp|limbic|septal|mammillary|uncus|dentate_gyrus|entorhinal|subiculum'),
    ('brain-deep', r'thalam|hypothalam|caudate|putamen|globus|lentiform|basal_ganglia|striatum|claustrum|subthalam|epithalam|pineal|internal_capsule|insula|habenula|accumbens'),
    ('brain-white', r'white_matter|corpus_callosum|commissure|radiation|capsule|centrum_semiovale|forceps|callosal|fasciculus|tapetum'),
    ('brain-frontal', r'frontal'),
    ('brain-parietal', r'parietal|postcentral|precuneus|supramarginal|angular_gyrus'),
    ('brain-temporal', r'temporal|heschl'),
    ('brain-occipital', r'occipital|cuneus|calcarine|lingual_gyrus|striate'),
    ('brain', r'brain|cerebr|cortex|gyrus|sulcus|lobe|hemisphere|encephal|fissure|diencephalon|telencephalon|olfactory_bulb|infundibul'),
    ('nerve', r'.'),
]
