"""Download the lesson-scene pictures (Microsoft Fluent Emoji, MIT licence) into static/vendor/fluent-emoji.

Run once from output_project_modified:  .venv/Scripts/python tools/get_pictures.py
The list of names here is the list the scene writer may choose from (utils/scenes.py reads the folder).
"""
import pathlib
import sys
import urllib.parse
import urllib.request

BASE = "https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/"
OUT = pathlib.Path(__file__).resolve().parent.parent / "static" / "vendor" / "fluent-emoji"

NAMES = """
Seedling|Herb|Deciduous tree|Evergreen tree|Palm tree|Cactus|Sunflower|Tulip|Fallen leaf|Leaf fluttering in wind|
Ear of rice|Mushroom|Sun|Sun behind cloud|Cloud|Cloud with rain|Cloud with lightning|Snowflake|Rainbow|Droplet|
Water wave|Fire|High voltage|Tornado|Fog|Thermometer|Globe showing Asia-Australia|Volcano|Mountain|Desert|
Desert island|National park|Camping|Ringed planet|Crescent moon|Full moon|Star|Glowing star|Comet|Rocket|Satellite|
Telescope|Microscope|Test tube|Petri dish|DNA|Magnet|Alembic|Gear|Hammer and wrench|Battery|Electric plug|
Light bulb|Magnifying glass tilted left|Balance scale|Abacus|Straight ruler|Triangular ruler|Bar chart|
Chart increasing|Pie|Input numbers|Brain|Anatomical heart|Lungs|Bone|Tooth|Eye|Ear|Footprints|Flexed biceps|
Red apple|Banana|Carrot|Ear of corn|Bread|Cooked rice|Glass of milk|Egg|Honeybee|Butterfly|Ant|Bug|Spider web|
Fish|Tropical fish|Whale|Octopus|Frog|Turtle|Snake|Bird|Eagle|Owl|Penguin|Chicken|Cow|Elephant|Lion|Tiger|
Monkey|Dog face|Cat face|Rabbit face|Horse|Camel|Dinosaur|Sauropod|Bacterium|Microbe|House|Classical building|
Castle|Factory|Hospital|School|Bridge at night|Locomotive|Automobile|Bicycle|Airplane|Sailboat|Ship|Compass|
World map|Scroll|Books|Open book|Memo|Pencil|Crown|Crossed swords|Shield|Money bag|Coin|Handshake|
Speech balloon|Thought balloon|Bell|Trophy|Sports medal|Party popper|Sparkles|Check mark button|Cross mark|
Red question mark|Light bulb|Hourglass done|Alarm clock|Calendar|Puzzle piece|Bullseye|Video game|Musical note|
Artist palette|Soccer ball|Cricket game|Teacher|Student|Recycling symbol|Wastebasket|Potted plant|Water pistol|
Atom symbol|Infinity|Plus|Minus|Multiply|Divide|Heavy equals sign|Up arrow|Down arrow|Right arrow|Left arrow|
Counterclockwise arrows button|Flag in hole|Map of Japan|Moai|Hut|Rock|Wood|Oil drum|Fuel pump|Wind face|
Ice|Snowman|Mosquito|Worm|Feather|Nest with eggs|Hatching chick|Baby chick|Sheep|Goat|Pig|Shark|Crab|Shrimp|
Lady beetle|Snail|Lotus|Rose|Hibiscus|Blossom|Maple leaf|Four leaf clover|Pill|Syringe|Stethoscope|Soap|
Toothbrush|Smiling face with sunglasses|Thinking face|Star-struck|Grinning face with big eyes|Face with monocle
"""

TONED = {"Teacher", "Student", "Flexed biceps", "Ear"}


def slug(name):
    return name.lower().replace(" ", "_").replace("-", "_")


def fetch(name):
    folder = urllib.parse.quote(name)
    paths = ([f"assets/{folder}/Default/Color/{slug(name)}_color_default.svg"] if name in TONED else []) + \
            [f"assets/{folder}/Color/{slug(name)}_color.svg"]
    for path in paths:
        try:
            with urllib.request.urlopen(BASE + path, timeout=30) as reply:
                return reply.read()
        except Exception:
            continue
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    names = sorted({n.strip() for n in NAMES.replace("\n", "").split("|") if n.strip()})
    missing = []
    for name in names:
        target = OUT / f"{slug(name)}.svg"
        if target.exists():
            continue
        data = fetch(name)
        if data and data.lstrip().startswith(b"<svg"):
            target.write_bytes(data)
        else:
            missing.append(name)
    licence = fetch_text(BASE + "LICENSE")
    if licence:
        (OUT / "LICENSE.txt").write_text("Microsoft Fluent Emoji, https://github.com/microsoft/fluentui-emoji\n\n" + licence,
                                         encoding="utf-8")
    print(f"{len(list(OUT.glob('*.svg')))} pictures ready; not found: {', '.join(missing) or 'none'}")
    return 0


def fetch_text(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as reply:
            return reply.read().decode("utf-8")
    except Exception:
        return None


if __name__ == "__main__":
    sys.exit(main())
