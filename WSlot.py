# imports
import bpy
from bpy.props import (
    FloatProperty,
    IntProperty,
    BoolProperty
)
from bpy_extras import object_utils
from mathutils import Vector, Quaternion
from math import pi
from .genFunctions import (
    moveVerts as move_V,
    bridgeLoops,
    coef
)

def build_slot_profile(half_dist, radius, seg_arc):
    """Генерирует 2D-контур слота против часовой стрелки (2 * (seg_arc + 1) точек)."""
    profile = []
    step_angle = pi / seg_arc

    # Правая полуокружность: индексы 0 .. seg_arc
    for i in range(seg_arc + 1):
        angle = -pi / 2.0 + i * step_angle
        quat = Quaternion((0.0, 0.0, 1.0), angle)
        pt = quat @ Vector((radius, 0.0, 0.0))
        pt.x += half_dist
        profile.append(pt)

    # Левая полуокружность: индексы seg_arc + 1 .. 2 * seg_arc + 1
    for i in range(seg_arc + 1):
        angle = pi / 2.0 + i * step_angle
        quat = Quaternion((0.0, 0.0, 1.0), angle)
        pt = quat @ Vector((radius, 0.0, 0.0))
        pt.x -= half_dist
        profile.append(pt)

    return profile

def build_solid_cap_faces(loop, seg_arc, has_center_quad, flip=False):
    """Крышка сплошного слота с отсечением дуг поперечными рёбрами."""
    faces = []
    r_bot = 0
    r_top = seg_arc
    l_top = seg_arc + 1
    l_bot = 2 * seg_arc + 1

    right_cap = loop[r_bot : r_top + 1]
    left_cap = loop[l_top : l_bot + 1]

    if flip:
        faces.append(tuple(reversed(right_cap)))
        if has_center_quad:
            faces.append((loop[r_bot], loop[l_bot], loop[l_top], loop[r_top]))
        faces.append(tuple(reversed(left_cap)))
    else:
        faces.append(tuple(right_cap))
        if has_center_quad:
            faces.append((loop[r_top], loop[l_top], loop[l_bot], loop[r_bot]))
        faces.append(tuple(left_cap))

    return faces

def build_hollow_cap_faces(out_loop, in_loop, seg_out, seg_in, has_center_quad, flip=False):
    """Крышка слота с внутренним вырезом (Quads при равной сегментации или чистые секции)."""
    faces = []

    if seg_out == seg_in:
        if flip:
            faces.extend(bridgeLoops(in_loop, out_loop, True))
        else:
            faces.extend(bridgeLoops(out_loop, in_loop, True))
        return faces

    o_r_bot, o_r_top = 0, seg_out
    o_l_top, o_l_bot = seg_out + 1, 2 * seg_out + 1

    i_r_bot, i_r_top = 0, seg_in
    i_l_top, i_l_bot = seg_in + 1, 2 * seg_in + 1

    sections = []
    sections.append(out_loop[o_r_bot : o_r_top + 1] + list(reversed(in_loop[i_r_bot : i_r_top + 1])))
    if has_center_quad:
        sections.append([out_loop[o_r_top], out_loop[o_l_top], in_loop[i_l_top], in_loop[i_r_top]])
    sections.append(out_loop[o_l_top : o_l_bot + 1] + list(reversed(in_loop[i_l_top : i_l_bot + 1])))
    if has_center_quad:
        sections.append([out_loop[o_l_bot], out_loop[o_r_bot], in_loop[i_r_bot], in_loop[i_l_bot]])

    for sec in sections:
        if flip:
            faces.append(tuple(reversed(sec)))
        else:
            faces.append(tuple(sec))

    return faces

# generate geometry
def geoGen_WSlot(
    length,
    radius_out,
    radius_in,
    use_inner,
    height,
    seg_arc_out,
    seg_arc_in,
    use_bounds,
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
    if radius_out < 0.0:
        radius_out = 0.0
    if radius_in < 0.0:
        radius_in = 0.0
    if length < 0.0:
        length = 0.0
    if height < 0.0:
        height = 0.0

    if radius_in > radius_out:
        radius_in = radius_out

    has_inner = use_inner and (radius_in > 0.00001) and ((radius_out - radius_in) > 0.00001)

    if use_bounds:
        center_dist = max(0.0, length - 2.0 * radius_out)
    else:
        center_dist = length

    half_dist = center_dist / 2.0
    has_center_quad = center_dist > 0.00001

    eff_rad_out = radius_out
    eff_rad_in = radius_in

    if coefficient:
        if radius_out > 0.0:
            full_seg_out = max(3, seg_arc_out * 2)
            eff_rad_out = radius_out / coef(full_seg_out)
        if has_inner and radius_in > 0.0:
            full_seg_in = max(3, seg_arc_in * 2)
            eff_rad_in = radius_in / coef(full_seg_in)

    profile_out = build_slot_profile(half_dist, eff_rad_out, seg_arc_out)
    profile_in = build_slot_profile(half_dist, eff_rad_in, seg_arc_in) if has_inner else []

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
            faces.extend(build_hollow_cap_faces(out_bottom, in_bottom, seg_arc_out, seg_arc_in, has_center_quad, flip=True))
            faces.extend(build_hollow_cap_faces(out_top, in_top, seg_arc_out, seg_arc_in, has_center_quad, flip=False))
        else:
            faces.extend(build_solid_cap_faces(out_bottom, seg_arc_out, has_center_quad, flip=True))
            faces.extend(build_solid_cap_faces(out_top, seg_arc_out, has_center_quad, flip=False))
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
            faces.extend(build_hollow_cap_faces(out_flat, in_flat, seg_arc_out, seg_arc_in, has_center_quad, flip=False))
        else:
            faces.extend(build_solid_cap_faces(out_flat, seg_arc_out, has_center_quad, flip=False))

    if centered and height > 0.0:
        move_V(verts, Vector((0.0, 0.0, -height / 2.0)))

    return verts, edges, faces

def update_WSlot(wData):
    return geoGen_WSlot(
        length=wData.siz_x,
        radius_out=wData.rad_1,
        radius_in=wData.rad_2,
        use_inner=wData.inn,
        height=wData.siz_z,
        seg_arc_out=wData.seg_1,
        seg_arc_in=wData.seg_2,
        use_bounds=wData.use_bounds,
        centered=wData.cent,
        coefficient=wData.coeff
    )

# add object WSlot
class Make_WSlot(bpy.types.Operator):
    """Create primitive wSlot"""
    bl_idname = "mesh.make_wslot"
    bl_label = "wSlot"
    bl_options = {'UNDO', 'REGISTER'}

    use_bounds: BoolProperty(
        name="By Outer Edges",
        description="Measure distance between outer arc edges instead of arc centers",
        default=False
    )

    length: FloatProperty(
        name="Distance",
        description="Distance between arc centers or outer edges",
        default=1.0,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    radius_out: FloatProperty(
        name="Radius",
        description="Outer radius of the end arcs",
        default=0.25,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    use_inner: BoolProperty(
        name="Use Inner Slot",
        description="Create hollow inner slot",
        default=False
    )

    radius_in: FloatProperty(
        name="Inner Radius",
        description="Inner radius of the hollow slot",
        default=0.125,
        min=0.0,
        soft_min=0.0,
        step=1,
        unit='LENGTH'
    )

    seg_arc_out: IntProperty(
        name="Arc Segments",
        description="Number of segments per outer arc",
        default=12,
        min=1,
        soft_min=1,
        step=1
    )

    seg_arc_in: IntProperty(
        name="Inner Arc Segments",
        description="Number of segments per inner arc",
        default=12,
        min=1,
        soft_min=1,
        step=1
    )

    height: FloatProperty(
        name="Height",
        description="Extrusion height of the slot",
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
        mesh = bpy.data.meshes.new("wSlot")

        wD = mesh.wData
        wD.use_bounds = self.use_bounds
        wD.siz_x = self.length
        wD.rad_1 = self.radius_out
        wD.inn = self.use_inner
        wD.rad_2 = self.radius_in
        wD.seg_1 = self.seg_arc_out
        wD.seg_2 = self.seg_arc_in
        wD.siz_z = self.height
        wD.cent = self.centered
        wD.coeff = self.coefficient
        wD.wType = 'WSLOT'

        mesh.from_pydata(*update_WSlot(wD))
        mesh.update()

        object_utils.object_data_add(context, mesh, operator=None)

        return {'FINISHED'}

# create UI panel
def draw_WSlot_panel(self, context):
    lay_out = self.layout

    from . import w_icons

    lay_out.use_property_split = True
    WData = context.object.data.wData

    if w_icons and "WSlot" in w_icons:
        icon_id = w_icons["WSlot"].icon_id
        lay_out.label(text="Type: wSlot", icon_value=icon_id)
    else:
        lay_out.label(text="Type: wSlot", icon='MESH_CAPSULE')

    lay_out.prop(WData, "use_bounds", text="Outer Edges Mode")

    col = lay_out.column(align=True)
    dist_label = "Total Length" if WData.use_bounds else "Center Distance"
    col.prop(WData, "siz_x", text=dist_label)
    col.prop(WData, "rad_1", text="Radius")

    if WData.inn:
        col.prop(WData, "rad_2", text="Inner Radius")

    col = lay_out.column(align=True)
    col.prop(WData, "seg_1", text="Arc Segments")
    if WData.inn:
        col.prop(WData, "seg_2", text="Inner Segments")

    lay_out.prop(WData, "siz_z", text="Height")

    lay_out.prop(WData, "inn", text="Use Inner Slot")
    lay_out.prop(WData, "cent", text="Centered")
    lay_out.prop(WData, "coeff", text="Coef")

# register
def reg_wSlot():
    bpy.utils.register_class(Make_WSlot)

# unregister
def unreg_wSlot():
    bpy.utils.unregister_class(Make_WSlot)