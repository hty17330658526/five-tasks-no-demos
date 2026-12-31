"""Generate the shared Piper workcells from the Menagerie model. SI units."""

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco as mj
import numpy as np

if __package__:
    from . import letters
else:
    import letters

ROOT = Path(__file__).resolve().parents[1]
PIPER = ROOT / "assets/agilex_piper/piper.xml"
TASKS = ("jepa_arrange", "jepa_perturb", "marker_insert", "airpods_insert", "rubiks_turn")
PI = math.pi
DT = 0.002


def vec(v):
    return " ".join(map(str, v))


def box(parent, name, xyz, half, **kw):
    return ET.SubElement(parent, "geom", name=name, pos=vec(xyz), size=vec(half), type="box", **kw)


def add_arm(root, source, index, mount, visuals):
    x, y, z, yaw = mount
    p = "LR"[index]
    bud = root.get("model") == "airpods_insert"
    fine = root.get("model").startswith("jepa") or bud
    pad_depth = 0.00175 if bud else 0.0025 if fine else 0.0035
    arm = ET.fromstring(ET.tostring(source.find("worldbody/body")))
    arm.attrib.update(pos=vec((x, y, z)), euler=vec((0, 0, yaw)))
    root.find("worldbody").append(arm)
    for i, body in enumerate(arm.iter("body")):
        body.set("name", p + body.get("name"))
        for g in body.findall("geom"):
            if not visuals or g.get("class") != "visual":
                body.remove(g)
        for j in body.findall("joint"):
            j.set("name", p + j.get("name"))
        attr = {"contype": str(2 << index), "conaffinity": str(5 if index == 0 else 3)}
        # Bounding capsules for the links, flat rubber pads on the stock jaws.
        if i >= 7:
            box(
                body,
                p + str(i),
                (0, -0.029 if i == 7 else 0.029, -pad_depth),
                (0.0045 if bud else 0.0065, 0.029, pad_depth) if fine else (0.012, 0.029, 0.0035),
                friction="2.2 .010 .0002" if fine else "2.2 .008 .0002",
                condim="6",
                priority="2",
                **attr,
            )
        elif i in (0, 2, 3, 5, 6):
            end = {
                0: "0 0 .11",
                2: ".28358 .028726 0",
                3: "-.24221 .068514 0",
                5: "0 .091 .0014165",
                6: "0 0 .05",
            }[i]
            ET.SubElement(
                body,
                "geom",
                type="capsule",
                size=".031",
                fromto="0 0 0 " + end,
                name=p + "link" + str(i),
                **attr,
            )
    for a in source.find("actuator"):
        kw = dict(a.attrib)
        for k in ("name", "joint"):
            kw[k] = p + kw[k]
        ET.SubElement(root.find("actuator"), "position", **kw)
    ET.SubElement(
        root.find("equality"),
        "joint",
        joint1=p + "joint8",
        joint2=p + "joint7",
        polycoef="0 -1 0 0 0",
        solref=".004 1",
    )


def scene(task, seed=0, word="JEPA", *, visuals=False):
    """An XML string, the two fixed mount poses and ordered goal positions."""
    rng = np.random.default_rng(seed)
    u = rng.uniform
    if task not in TASKS:
        raise ValueError(task)
    if not (word.isascii() and word.isalpha() and 2 <= len(word) <= 6):
        raise ValueError("Use 2 to 6 letters, A-Z")
    source = ET.parse(PIPER)
    root = ET.fromstring(f'''<mujoco model="{task}">
    <compiler angle="radian"/>
    <option timestep="{DT}" integrator="implicitfast" cone="elliptic" impratio="15" tolerance="1e-9"/>
    <default>
        <geom solref=".005 1" solimp=".95 .99 .001" friction=".65 .003 .0002"/>
    </default>
    <worldbody/>
    <equality/>
    <actuator/>
    </mujoco>''')
    if visuals:
        root.find("compiler").set("meshdir", str(PIPER.parent / "assets"))
        root.append(source.find("asset"))
    root.find("default").append(source.find("default/default"))
    mounts = [[s * 0.205, 0.184, 0.10, -PI / 2] for s in (-1, 1)]
    if task.startswith("jepa"):
        mounts = [[s * 0.164, 0.186, 0.10, -PI / 2] for s in (-1, 1)]
    if task == "rubiks_turn":
        mounts = [[-0.61, -0.0014165, 0, 0], [0.61, 0.0014165, 0, PI]]
    if task == "airpods_insert":
        mounts = [[-0.49, -0.0014165, 0.022, 0], [0.43, 0.17, 0.08, PI]]
    if task == "marker_insert":
        mounts = [[-0.627, -0.0014165, 0.06, 0], [0.627, 0.0014165, 0.06, PI]]
    world = root.find("worldbody")
    box(world, "table", (0, 0, -0.025), (0.78, 0.45, 0.025))
    for i, mount in enumerate(mounts):
        add_arm(root, source, i, mount, visuals)
        x, y, h, _ = mount
        if h:
            ET.SubElement(
                world,
                "geom",
                name=f"foot{i}",
                type="cylinder",
                pos=vec((x, y, h / 2)),
                size=vec((0.061, h / 2)),
            )

    def free(i, xyz, yaw=0):
        b = ET.SubElement(world, "body", name=f"item{i}", pos=vec(xyz), euler=vec((0, 0, yaw)))
        ET.SubElement(b, "freejoint")
        return b

    if task.startswith("jepa"):
        n = len(word)
        goals = [[(i - (n - 1) / 2) * 0.079, -0.112, letters.HEIGHT / 2] for i in range(n)]
        order = rng.permutation(n)
        if np.all(order == np.arange(n)):
            order = order[::-1]
        for i, j in enumerate(order):
            x = (j - (n - 1) / 2) * 0.107 + u(-0.006, 0.006)
            b = free(i, [x, u(-0.003, 0.03), letters.HEIGHT / 2 + 0.0001], u(-0.30, 0.30))
            goals[i].extend(letters.solid(b, word[i].upper(), i))
    elif task == "marker_insert":
        # Mirrored pickups. Both markers share one unobstructed cup.
        goals = [[-0.017, 0, 0.066], [0.017, 0, 0.066]]
        for i, side in enumerate((-1, 1)):
            b = free(i, [side * u(0.248, 0.304), u(-0.094, -0.012), 0.0091], PI*i + u(-0.4, 0.4))
            ET.SubElement(
                b, "geom", name=f"pen{i}", type="cylinder", size=".0085 .061",
                euler=vec((0, PI / 2, 0)), mass=".012", rgba=".96 .96 .95 1",
            )
            # Flat clip prevents rolling. The cap and grip rotate with the barrel.
            color = ".04 .16 .47 1" if not i else ".76 .07 .05 1"
            box(b, f"clip{i}", (0, 0, -0.0075), (0.048, 0.004, 0.0015), mass=".0005")
            box(b, f"grip{i}", (0.025, 0, 0), (0.016, 0.009, 0.004), mass=".001", rgba=color)
            box(b, f"cap{i}", (-0.0605, 0, 0), (0.0015, 0.0065, 0.0065), mass=".0005", rgba=color)
        cup = ET.SubElement(world, "body", name="cup")
        sage = ".57 .72 .58 1"
        ET.SubElement(cup, "geom", name="floor", type="cylinder", size=".038 .002", pos="0 0 .002", rgba=sage)
        for i in range(24):
            a = i * PI / 12
            box(
                cup, f"rim{i}",
                (0.036 * math.cos(a), 0.036 * math.sin(a), 0.033),
                (0.002, 0.005, 0.033),
                euler=vec((0, 0, a)), rgba=sage,
            )
    elif task == "airpods_insert":
        # The earpiece lies sideways on its shell and stem. Local +X is the
        # stem axis. A horizontal approach after a quarter turn puts +X up.
        x, y = u(0.126, 0.165), u(-0.061, 0.061)
        a = math.atan2(y, x + 0.49) + u(-0.035, 0.035)
        goals = [[x, y, 0.035, a]]
        b = free(0, [u(-0.156, -0.104), u(-0.048, 0.052), 0.0081], u(-0.61, 0.61))
        ET.SubElement(
            b,
            "geom",
            name="stem",
            type="cylinder",
            size=".004 .012",
            pos="-.016 0 -.004",
            euler=vec((0, PI / 2, 0)),
            mass=".0021",
        )
        box(b, "contact", (-0.028, 0, -0.00395), (0.001, 0.0024, 0.00405), mass=".00015")
        ET.SubElement(
            b,
            "geom",
            name="earpiece",
            type="ellipsoid",
            size=".0106 .0086 .008",
            pos=".00065 0 .0021",
            euler="0 1.02 0",
            mass=".0018",
        )
        # Narrow flats at the shell's parting line form the two contact patches.
        box(b, "band", (0, 0, 0), (0.004, 0.00865, 0.0035), mass=".0003")
        case = ET.SubElement(world, "body", name="case", pos=vec((x, y, 0)), euler=vec((0, 0, a)))
        # The datum is the grip centre over the right well. Each stem bore
        # sits 4 mm towards the outside, the speaker protrudes inwards.
        center = -0.013
        box(case, "rest", (center, 0, 0.00175), (0.038, 0.031, 0.00175))
        box(case, "liner", (center, 0, 0.00475), (0.026, 0.013, 0.00125))
        for side in (-1, 1):
            for i in range(20):
                t = i * PI / 10
                for name, r, w, z, h, offset in (
                    ("well", 0.00845, 0.003, 0.015, 0.009, 0.017),
                    ("socket", 0.0128, 0.00105, 0.027, 0.003, 0.013),
                ):
                    box(
                        case,
                        f"{name}{side}_{i}",
                        (center + side * offset + r * math.cos(t), r * math.sin(t), z),
                        (w, (r + w) * 0.16, h),
                        euler=vec((0, 0, t)),
                    )
            box(case, f"side{side}", (center, 0.01385 * side, 0.0165), (0.018, 0.0014, 0.0135))
            box(case, f"end{side}", (center + 0.026 * side, 0, 0.017), (0.002, 0.007, 0.012))
        box(case, "lid", (center, 0.0287, 0.040), (0.028, 0.0056, 0.0153), euler="-.555 0 0")
    else:
        z = 0.17
        goals = [[0, 0, z]]
        box(world, "stand", (-0.01, 0, 0.07), (0.017, 0.028, 0.07))
        b = free(0, [u(-0.0008, 0.0008), u(-0.001, 0.001), z + 0.0001], u(-0.018, 0.018))
        box(b, "core", (-0.01, 0, 0), (0.02, 0.03, 0.03), mass=".073")
        # Right layer starts one quarter turn from solved. The live joint
        # rotates that rigid layer and every sticker attached to it.
        face = ET.SubElement(b, "body", name="face", pos=".0202 0 0", euler=vec((-PI / 2, 0, 0)))
        ET.SubElement(
            face,
            "joint",
            name="turn",
            type="hinge",
            axis="1 0 0",
            frictionloss=".0025",
            damping=".0007",
            range="-.01 1.58",
            solreflimit=".006 1",
        )
        box(face, "slab", (0, 0, 0), (0.0098, 0.03, 0.03), mass=".026")
    if visuals and task.startswith(("jepa", "airpods")):
        if __package__:
            from .visuals import decorate
        else:
            from visuals import decorate
        decorate(root, word, letters.COLORS)
    return ET.tostring(root, encoding="unicode"), mounts, goals


def start(task, seed=0, word="JEPA", *, visuals=False):
    if __package__:
        from .policy import Policy
    else:
        from policy import Policy
    xml, b, g = scene(task, seed, word, visuals=visuals)
    m = mj.MjModel.from_xml_string(xml)
    d = mj.MjData(m)
    agent = Policy(task, b, g)
    d.qpos[:16].reshape(2, 8)[:, :6] = agent.home
    d.qpos[:16].reshape(2, 8)[:, 6:] = [0.035, -0.035]
    mj.mj_forward(m, d)
    return m, d, agent
