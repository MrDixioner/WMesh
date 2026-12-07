# imports
import bpy
from bpy.props import (
    FloatProperty,
    IntProperty,
    BoolProperty
)
from bpy_extras import object_utils
from mathutils import Vector, Quaternion
from math import pi, sin, cos
from .genFunctions import (
    moveVerts as move_V,
    bridgeLoops,
    coef
)

def build_arc_slot_profile(main_radius, slot_radius, arc_angle, seg_arc, seg_path):
    """
    Генерирует 2D-контур дугового паза против часовой стрелки в плоскости XY.
    Осевая дуга имеет радиус main_radius и симметрично расположена вокруг оси +Y (от pi/2 - arc_angle/2 до pi/2 + arc_angle/2).
    """
    profile = []
    half_angle = arc_angle / 2.0
    start_angle = pi / 2.0 - half_angle
    end_angle = pi / 2.0 + half_angle

    # Ограничиваем радиус паза, чтобы внутренняя дуга не выворачивалась
    r_slot = min(slot_radius, main_radius) if main_radius > 0.0 else 0.0

    step_end = pi / seg_arc
    step_path = arc_angle / seg_path

    # 1. Правый (начальный) торец на угле start_angle (индексы 0 .. seg_arc)
    c_start = Vector((main_radius * cos(start_angle), main_radius * sin(start_angle), 0.0))
    dir_rad_start = Vector((cos(start_angle), sin(start_angle), 0.0))
    dir_tan_start = Vector((sin(start_angle), -cos(start_angle), 0.0))

    for i in range(seg_arc + 1):
        theta = -pi / 2.0 + i * step_end
        pt = c_start + dir_tan_start * (r_slot * cos(theta)) + dir_rad_start * (r_slot * sin(theta))
        profile.append(pt)

    # 2. Внешняя дуга от start_angle до end_angle (промежуточные точки, если seg_path > 1)
    r_outer = main_radius + r_slot
    if arc_angle > 0.00001 and seg_path > 1:
        for i in range(1, seg_path):
            ang = start_angle + i * step_path
            profile.append(Vector((r_outer * cos(ang), r_outer * sin(ang), 0.0)))

    # 3. Левый (конечный) торец на угле end_angle (индексы seg_arc + seg_path .. 2*seg_arc + seg_path)
    c_end = Vector((main_radius * cos(end_angle), main_radius * sin(end_angle), 0.0))
    dir_rad_end = Vector((cos(end_angle), sin(end_angle), 0.0))
    dir_tan_end = Vector((-sin(end_angle), cos(end_angle), 0.0))

    for i in range(seg_arc + 1):
        theta = -pi / 2.0 + i * step_end
        pt = c_end + dir_tan_end * (r_slot * cos(theta)) - dir_rad_end * (r_slot * sin(theta))
        profile.append(pt)

    # 4. Внутренняя дуга от end_angle до start_angle (промежуточные точки, если seg_path > 1)
    r_inner = main_radius - r_slot
    if arc_angle > 0.00001 and seg_path > 1:
        for i in range(1, seg_path):
            ang = end_angle - i * step_path
            profile.append(Vector((r_inner * cos(ang), r_inner * sin(ang), 0.0)))

    return profile

def build_solid_arc_cap(loop, seg_arc, seg_path, has_body, flip=False):
    """Крышка сплошного дугового паза с отсечением торцевых полукругов."""
    faces = []
    s_in = 0
    s_out = seg_arc
    e_out = seg_arc + seg_path
    e_in = 2 * seg_arc + seg_path

    start_cap = loop[s_in : s_out + 1]
    end_cap = loop[e_out : e_in + 1]

    # Центральная дуговая лента между торцами
    body_poly = loop[s_out : e_out + 1] + loop[e_in:] + [loop[s_in]]

    if flip:
        faces.append(tuple(reversed(start_cap)))
        if has_body:
            faces.append(tuple(reversed(body_poly)))
        faces.append(tuple(reversed(end_cap)))
    else:
        faces.append(tuple(start_cap))
        if has_body:
            faces.append(tuple(body_poly))
        faces.append(tuple(end_cap))

    return faces

def build_hollow_arc_cap(out_loop, in_loop, seg_arc_out, seg_arc_in, seg_path, has_body, flip=False):
    """Крышка дугового паза с внутренним вырезом."""
    faces = []

    if seg_arc_out == seg_arc_in:
        if flip:
            faces.extend(bridgeLoops(in_loop, out_loop, True))
        else:
            faces.extend(bridgeLoops(out_loop, in_loop, True))
        return faces

    o_s_in, o_s_out = 0, seg_arc_out
    o_e_out, o_e_in = seg_arc_out + seg_path, 2 * seg_arc_out + seg_path

    i_s_in, i_s_out = 0, seg_arc_in
    i_e_out, i_e_in = seg_arc_in + seg_path, 2 * seg_arc_in + seg_path

    sections = []
    # 1. Начальный торец
    sections.append(out_loop[o_s_in : o_s_out + 1] + list(reversed(in_loop[i_s_in : i_s_out + 1])))
    # 2. Внешняя дуговая стенка
    if has_body:
        sections.append(out_loop[o_s_out : o_e_out + 1] + list(reversed(in_loop[i_s_out : i_e_out + 1])))
    # 3. Конечный торец
    sections.append(out_loop[o_e_out : o_e_in + 1] + list(reversed(in_loop[i_e_out : i_e_in + 1])))
    # 4. Внутренняя дуговая стенка
    if has_body:
        o_inner_chain = out_loop[o_e_in:] + [out_loop[o_s_in]]
        i_inner_chain = in_loop[i_e_in:] + [in_loop[i_s_in]]
        sections.append(o_inner_chain + list(reversed(i_inner_chain)))

    for sec in sections:
        if flip:
            faces.append(tuple(reversed(sec)))
        else:
            faces.append(tuple(sec))

    return faces

# generate geometry
def geoGen_WArcSlot(
    main_radius,
    arc_angle,
    slot_radius_out,
    slot_radius_in,
    use_inner,
    height,
    seg_arc_out,
    seg_arc_in,
    seg_path,
    centered,
    coefficient
):
    verts = []
    edges = []
    faces = []

    if seg_arc_out < 1:
        seg_arc_out = 1
    if seg_arc_in < 1:
        seg_arc_in = 1
    if seg_path < 1:
        seg_path = 1
    if main_radius < 0.0:
        main_radius = 0.0
    if slot_radius_out < 0.0:
        slot_radius_out = 0.0
    if slot_radius_in < 0.0:
        slot_radius_in = 0.0
    if height < 0.0:
        height = 0.0

    # Ограничиваем угол до 2*pi и радиусы
    arc_angle = max(0.0, min(2.0 * pi, arc_angle))
    if slot_radius_out > main_radius:
        slot_radius_out = main_radius
    if slot_radius_in > slot_radius_out:
        slot_radius_in = slot_radius_out

    has_body = arc_angle > 0.00001
    if not has_body:
        seg_path = 1

    has_inner = use_inner and (slot_radius_in > 0.00001) and ((slot_radius_out - slot_radius_in) > 0.00001)

    # Учёт коэффициента усадки после Subdivision Surface
    eff_rad_out = slot_radius_out
    eff_rad_in = slot_radius_in

    if coefficient:
        if slot_radius_out > 0.0:
            full_seg_out = max(3, seg_arc_out * 2)
            eff_rad_out = slot_radius_out / coef(full_seg_out)
        if has_inner and slot_radius_in > 0.0:
            full_seg_in = max(3, seg_arc_in * 2)
            eff_rad_in = slot_radius_in / coef(full_seg_in)

    profile_out = build_arc_slot_profile(main_radius, eff_rad_out, arc_angle, seg_arc_out, seg_path)
    profile_in = build_arc_slot_profile(main_radius, eff_rad_in, arc_angle, seg_arc_in, seg_path) if has_inner else []

    if height > 0.00001:
        out_bottom = []
        for pt in profile_out:
            out_bottom.append(len(verts))
            verts.append(Vector((pt.x, pt.y, 0.0)))

        out_top = []
        for pt in profile_out:
            out_top.append(len(verts))
            verts.append(Vector((pt.x, pt.y, height)))

        faces.extend(bridgeLoops(out_bottom, out_top, True))

        if has_inner:
            in_bottom = []
            for pt in profile_in:
                in_bottom.append(len(verts))
                verts.append(Vector((pt.x, pt.y, 0.0)))

            in_top = []
            for pt in profile_in:
                in_top.append(len(verts))
                verts.append(Vector((pt.x, pt.y, height)))

            faces.extend(bridgeLoops(in_top, in_bottom, True))
            faces.extend(build_hollow_arc_cap(out_bottom, in_bottom, seg_arc_out, seg_arc_in, seg_path, has_body, flip=True))
            faces.extend(build_hollow_arc_cap(out_top, in_top, seg_arc_out, seg_arc_in, seg_path, has_body, flip=False))
        else:
            faces.extend(build_solid_arc_cap(out_bottom, seg_arc_out, seg_path, has_body, flip=True))
            faces.extend(build_solid_arc_cap(out_top, seg_arc_out, seg_path, has_body, flip=False))
    else:
        out_flat = []
        for pt in profile_out:
            out_flat.append(len(verts))
            verts.append(Vector((pt.x, pt.y, 0.0)))

        if has_inner:
            in_flat = []
            for pt in profile_in:
                in_flat.append(len(verts))
                verts.append(Vector((pt.x, pt.y, 0.0)))
            faces.extend(build_hollow_arc_cap(out_flat, in_flat, seg_arc_out, seg_arc_in, seg_path, has_body, flip=False))
        else:
            faces.extend(build_solid_arc_cap(out_flat, seg_arc_out, seg_path, has_body, flip=False))

    if centered and height > 0.0:
        move_V(verts, Vector((0.0, 0.0, -height / 2.0)))

    return verts, edges, faces

def update_WArcSlot(wData):
    return geoGen_WArcSlot(
        main_radius=wData.rad_1,
        arc_angle=wData.sec_f,
        slot_radius_out=wData.rad_2,
        slot_radius_in=wData.rad_3,
        use_inner=wData.inn,
        height=wData.siz_z,
        seg_arc_out=wData.seg_1,
        seg_arc_in=wData.seg_2,
        seg_path=wData.seg_3,
        centered=wData.cent,
        coefficient=wData.coeff
    )

# add object WArcSlot
class Make_WArcSlot(bpy.types.Operator):
    """Create primitive wArcSlot"""
    bl_idname = "mesh.make_warcslot"
    bl_label = "wArcSlot"
    bl_options = {'UNDO', 'REGISTER'}

    main_radius: FloatProperty(
        name="Centerline Radius",
        description="Radius of the main centerline arc",
        default=1.0,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    arc_angle: FloatProperty(
        name="Arc Angle",
        description="Sweep angle of the arc slot",
        default=pi / 2.0,
        min=0.0,
        max=2.0 * pi,
        soft_min=0.0,
        soft_max=2.0 * pi,
        step=10,
        unit='ROTATION'
    )

    slot_radius_out: FloatProperty(
        name="Slot Radius",
        description="Outer radius of the slot ends",
        default=0.2,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    use_inner: BoolProperty(
        name="Use Inner Slot",
        description="Create hollow inner arc slot",
        default=False
    )

    slot_radius_in: FloatProperty(
        name="Inner Radius",
        description="Inner radius of the hollow arc slot",
        default=0.1,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    seg_arc_out: IntProperty(
        name="End Segments",
        description="Number of segments per outer end arc",
        default=12,
        min=1,
        soft_min=1,
        step=1
    )

    seg_arc_in: IntProperty(
        name="Inner End Segments",
        description="Number of segments per inner end arc",
        default=12,
        min=1,
        soft_min=1,
        step=1
    )

    seg_path: IntProperty(
        name="Path Segments",
        description="Number of segments along the main arc path",
        default=16,
        min=1,
        soft_min=1,
        step=1
    )

    height: FloatProperty(
        name="Height",
        description="Extrusion height of the arc slot",
        default=0.2,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    centered: BoolProperty(
        name="Centered",
        description="Center origin vertically or place at bottom",
        default=True
    )

    coefficient: BoolProperty(
        name="Coef",
        description="Application of shrinkage coefficient",
        default=False
    )

    def execute(self, context):
        mesh = bpy.data.meshes.new("wArcSlot")

        wD = mesh.wData
        wD.rad_1 = self.main_radius
        wD.sec_f = self.arc_angle
        wD.rad_2 = self.slot_radius_out
        wD.inn = self.use_inner
        wD.rad_3 = self.slot_radius_in
        wD.seg_1 = self.seg_arc_out
        wD.seg_2 = self.seg_arc_in
        wD.seg_3 = self.seg_path
        wD.siz_z = self.height
        wD.cent = self.centered
        wD.coeff = self.coefficient
        wD.wType = 'WARCSLOT'

        mesh.from_pydata(*update_WArcSlot(wD))
        mesh.update()

        object_utils.object_data_add(context, mesh, operator=None)

        return {'FINISHED'}

# create UI panel
def draw_WArcSlot_panel(self, context):
    lay_out = self.layout

    from . import w_icons

    lay_out.use_property_split = True
    WData = context.object.data.wData

    if w_icons and "WArcSlot" in w_icons:
        icon_id = w_icons["WArcSlot"].icon_id
        lay_out.label(text="Type: wArcSlot", icon_value=icon_id)
    else:
        lay_out.label(text="Type: wArcSlot", icon='MESH_TORUS')

    col = lay_out.column(align=True)
    col.prop(WData, "rad_1", text="Centerline Radius")
    col.prop(WData, "sec_f", text="Arc Angle")

    col = lay_out.column(align=True)
    col.prop(WData, "rad_2", text="Slot Radius")
    if WData.inn:
        col.prop(WData, "rad_3", text="Inner Radius")

    col = lay_out.column(align=True)
    col.prop(WData, "seg_1", text="End Segments")
    if WData.inn:
        col.prop(WData, "seg_2", text="Inner Segments")
    col.prop(WData, "seg_3", text="Arc Segments")

    lay_out.prop(WData, "siz_z", text="Height")

    lay_out.prop(WData, "inn", text="Use Inner Slot")
    lay_out.prop(WData, "cent", text="Centered")
    lay_out.prop(WData, "coeff", text="Coef")

# register
def reg_wArcSlot():
    bpy.utils.register_class(Make_WArcSlot)

# unregister
def unreg_wArcSlot():
    bpy.utils.unregister_class(Make_WArcSlot)