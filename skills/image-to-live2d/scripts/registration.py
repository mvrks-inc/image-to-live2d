"""Map production cues to model IDs without renaming source assets."""
from pathlib import Path

from action_metadata import is_custom_id, validate_entries
from make_motion import read
from model_package import decode, formatted, require

PRESETS = Path(__file__).resolve().parent.parent / 'assets/custom-actions.json'
KINDS = {'expressions': 'CustomExpressions', 'motions': 'CustomMotions'}
# Output-only renames for the standard-tag version. The production tag "emphasize"
# is the quick point and "excited" is the peace sign (see SKILL.md, "Gesture names").
STANDARD_MOTIONS = {'present': 'emphasize', 'think': 'thinking'}


# Metadata for overrides of existing, known performances. For externally made clips
# the author supplies the meaning after previewing the actual movement.
# Descriptions are in English. Display labels carry English and Japanese.
FACES = {
    'happy': ('Smile', '笑顔', 'Narrows the eyes and smiles brightly. For greetings and sympathy.'),
    'gentle': ('Gentle', '穏やか', 'Smiles kindly and guides calmly.'),
    'surprise': ('Surprise', '驚き', 'Opens the eyes wide. For unexpected findings and new information.'),
    'sad': ('Sad', '悲しみ', 'Lowers the eyebrows in sadness. For disappointing news.'),
    'serious': ('Serious', '真剣', 'Firms up the face to give an important warning.'),
    'embarrassed': ('Shy', '照れ', 'Narrows the eyes and looks bashful. For reacting to praise.'),
    'thinking': ('Thinking', '考える', 'Shows thought with the eyebrows and gaze. For questions and reasoning.'),
    'angry': ('Angry', '怒り', 'Knits the eyebrows to show displeasure or a strong denial.'),
    'proud': ('Proud', '得意げ', 'Raises one eyebrow and looks confident. For announcing results.'),
    'confused': ('Confused', '戸惑い', 'Sets the eyebrows unevenly to show puzzlement. For unexpected answers.'),
    'amused': ('Amused', '愉快', 'Narrows the eyes and laughs. For fun stories and jokes.'),
    'excited': ('Delighted', '大喜び', 'Widens the eyes and beams with joy. For success and happy surprises.'),
}
MOVES = {
    'wave': ('Wave', '手振り', 'Waves an open hand beside the face. For greetings when appearing or leaving.', 'speaker'),
    'nod': ('Nod', 'うなずき', 'Moves the head up and down to show agreement or understanding.', 'any'),
    'shake_head': ('Head shake', '首振り', 'Shakes the head from side to side to deny or correct.', 'any'),
    'head_tilt': ('Head tilt', '首かしげ', 'Tilts the head to show a question. For questions and thinking.', 'any'),
    'fist_pump': ('Fist pump', 'ガッツポーズ', 'Raises a fist and pumps it a little. For achievements and cheering.', 'any'),
    'thumbs_up': ('Thumbs-up', 'サムズアップ', 'Raises the thumb and nods lightly to agree or recommend.', 'any'),
    'point': ('Finger point', '指差し', 'Points diagonally up and holds the hand for a moment. For introducing a chart.', 'speaker'),
    'shrug': ('Shrug', '肩すくめ', 'Turns one palm up and shrugs to show bewilderment.', 'any'),
}


def describe(kind, source):
    if kind=='expressions' and source in FACES:
        en, ja, desc = FACES[source]
        return dict(Label={'en':en, 'ja':ja}, Description=desc)
    if kind=='motions':
        if source in MOVES:
            en, ja, desc, role = MOVES[source]
            return dict(Label={'en':en, 'ja':ja}, Description=desc, Role=role)
        for spec in read(PRESETS)['motions'].values():
            if spec['From']==source:
                return {k:v for k,v in spec.items() if k!='From'}
    return {}


def rules(config, directory):
    require(set(config) <= set(KINDS), 'The keys of the custom settings are expressions and motions')
    out = {}
    for kind in KINDS:
        specs = config.get(kind, {})
        require(isinstance(specs, dict), f'{kind} must be an object keyed by custom IDs')
        by_source = {}
        declared = {}
        for tag, rule in specs.items():
            require(is_custom_id(tag) and isinstance(rule, dict), f'Check the custom ID and its settings: {tag}')
            require(('From' in rule) != ('File' in rule), f'{tag}: give exactly one of From and File')
            source = rule.get('From', tag)
            require(isinstance(source, str) and source and source not in by_source,
                    f'{tag}: the production tag is empty or duplicated')
            file = None
            if 'File' in rule:
                path = rule['File']
                suffix = '.exp3.json' if kind == 'expressions' else '.motion3.json'
                require(isinstance(path, str) and path.endswith(suffix), f'{tag}: give a {suffix} file')
                file = directory / path
            else:
                require(not source.startswith('custom_'), 'From takes a production tag')
            fields = describe(kind, source) if file is None else {}
            fields.update({k:v for k,v in rule.items() if k not in ('File', 'From')})
            declared[tag] = fields
            by_source[source] = (tag, fields, file)
        if declared:
            validate_entries(declared, kind, motion=kind=='motions')
        out[kind] = by_source
    return out


def check_ids(kind, entries, existing):
    """An alias may relabel its own cue, but must never shadow another cue."""
    for source, (tag, _, file) in entries.items():
        if file is None and source == tag:
            continue
        require(tag not in existing and (tag == source or tag not in entries),
                f'{kind}/{tag}: this ID is already in use. Choose another ID for the custom action')


def prepare(path, automatic, add_e, add_m):
    presets = read(PRESETS) if automatic or path else {}
    builtins = rules(presets if automatic else {}, PRESETS.parent)
    supplied = rules(read(path) if path else {}, path.parent if path else PRESETS.parent)
    if path:
        require(any(supplied.values()), 'Give at least one custom ID')
        check_ids('expressions', supplied['expressions'], FACES)
        moves = MOVES.keys() | {item['From'] for item in presets['motions'].values()}
        check_ids('motions', supplied['motions'], moves)
    additions = []
    for kind, extra in zip(KINDS, (add_e, add_m)):
        merged = builtins[kind]
        merged.update(supplied[kind])
        aliases = {tag:key for key,(tag,_,_) in merged.items()}
        require(len(merged)==len(aliases), f'{kind} has the same custom ID more than once')
        result = [aliases.get(tag,tag) for tag in extra]
        require(len(set(result))==len(result), f'{kind}: the added tags are duplicated')
        additions.append(list(dict.fromkeys(result + list(supplied[kind]))))
    return builtins, *additions


def import_clip(path, kind, limits):
    raw = path.read_text(encoding='utf-8-sig')
    doc = decode(raw)
    require(isinstance(doc, dict), 'A custom material must be a JSON object')
    if kind == 'expressions':
        require(doc.get('Type')=='Live2D Expression', 'Check the Type of the held expression')
        entries = doc['Parameters']
        for item in entries:
            if item.get('Blend','Add') == 'Overwrite' and item['Id'] in limits:
                lo,hi = limits[item['Id']]
                require(lo<=item['Value']<=hi, f"Expression value outside the range: {item['Id']}")
    else:
        entries = doc['Curves']
        require(all(p.get('Target')=='Parameter' for p in entries),
                'An added one-shot must use Parameter curves of this model')
    ids = [p['Id'] for p in entries]
    require(ids and len(ids)==len(set(ids)) and set(ids)<=set(limits),
            'The custom material has empty, duplicated or nonexistent axes')
    return formatted(doc,raw)


def assign(model, table, selected):
    """Only selected cues receive declarations. Production tag and live tag stay distinct."""
    refs = model['FileReferences']
    exports = []
    for (kind,key), tags in zip(KINDS.items(),selected):
        faces = kind == 'expressions'
        entries = refs['Expressions'] if faces else refs['Motions']['Motion']
        public, declarations = [], {}
        for entry, name in zip(entries,tags,strict=True):
            tag = name if faces else STANDARD_MOTIONS.get(name, name)
            if name in table[kind]:
                tag, metadata, _ = table[kind][name]
                declarations[tag] = metadata
            entry['Name' if faces else 'Type'] = tag
            public.append(tag)
        require(len(set(public))==len(public), f'{kind}: the registration tags are duplicated')
        if declarations:
            model[key] = declarations
        exports.append(public)
    return exports
