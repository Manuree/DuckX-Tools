import bmesh
import bpy
import random
import math
from mathutils import Vector
from bpy.types import (Context, Event, Operator, Panel)
from bpy.props import (EnumProperty, PointerProperty, StringProperty, FloatVectorProperty, FloatProperty, IntProperty, BoolProperty)
from . import func_core
from ..icon_reg import *

_props = {
    #Decals Tools
    "decal_ring_set" : BoolProperty(name="Ring Decal Setting", default=False),
    "decal_ring_mat" : PointerProperty(type=bpy.types.Material, description="Material Assign to Ring Decal")

}
  
class Duckx_OT_DecalRing(Operator):
    bl_idname = "duckx_tools.decal_ring"
    bl_label = "Ring Decal"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Ring shape decal"

    decalAxis : EnumProperty(name="Axis", items=[("X", "X", "", "SEQUENCE_COLOR_01", 1), ("Y", "Y", "", "SEQUENCE_COLOR_04", 2), ("Z", "Z", "", "SEQUENCE_COLOR_05", 3)])
    orient : IntProperty(name="Orient Index", default=0, min=0)
    offset : FloatProperty(name="Offset", default=0.002, precision=5, step=0.0010)
    height : FloatProperty(name="Height", default=0.126)
    uv_position : FloatVectorProperty(name="UV Position : ", subtype="XYZ")
    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.tool_settings.mesh_select_mode[2]
    
    def invoke(self, context, event):
        self.orient = 0
        return self.execute(context)
        # print(self.orient)
        # if event.shift:
        #     self.hide_all = False
        #     return self.execute(context)
        # else:
        #     return self.execute(context)
    def draw(self, context):
        scene = context.scene
        duckx_tools = scene.duckx_tools
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "decalAxis", expand=True)
        layout.prop(self, "orient")
        layout.prop(self, "offset")
        layout.prop(self, "height")
        layout.prop(self, "uv_position")
        layout.prop(duckx_tools, "decal_ring_mat", text="Material")
        
    def execute(self, context):
        scene = context.scene
        duckx_tools = scene.duckx_tools
        bpy.context.scene.tool_settings.use_mesh_automerge = False
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
        if self.decalAxis == "Y":
            decalStart = (0, -self.height*0.5, 0)
            decalEnd = (0, self.height, 0)
        elif self.decalAxis == "X":
            decalStart = (-self.height*0.5, 0, 0)
            decalEnd = (self.height, 0, 0)   
        elif self.decalAxis == "Z":
            decalStart = (0, 0, -self.height*0.5)
            decalEnd = (0, 0, self.height)

        obj = bpy.context.edit_object
        me = obj.data
        bm = bmesh.from_edit_mesh(me)
        bm.faces.ensure_lookup_table()

        # ==========================================
        # 1 & 2. สร้าง Layer ชั่วคราว ค้นหา Island และ Tag ทันที
        # ==========================================
        # สร้าง หรือดึง Layer สำหรับเก็บ Tag
        tag_layer = bm.faces.layers.int.get("temp_island_tag") or bm.faces.layers.int.new("temp_island_tag")

        # ล้างค่า Tag เก่าทั้งหมด (เพื่อความปลอดภัยหากรันซ้ำ)
        for f in bm.faces:
            f[tag_layer] = 0

        # ดึง Face ที่ถูกเลือกทั้งหมด
        selected_faces = set(f for f in bm.faces if f.select)
        island_id = 1

        # Flood-fill หาความเชื่อมโยง
        while selected_faces:
            start_face = selected_faces.pop()
            faces_to_check = [start_face]
            
            while faces_to_check:
                f = faces_to_check.pop()
                
                # *** กำหนด ID ลง Tag Layer ทันที ไม่ต้องเก็บ Face ลง List ***
                f[tag_layer] = island_id 
                
                # หา Face ที่เชื่อมต่อกัน
                for edge in f.edges:
                    for linked_face in edge.link_faces:
                        if linked_face in selected_faces:
                            selected_faces.remove(linked_face)
                            faces_to_check.append(linked_face)
                            
            # ขยับ ID ไปเป็นของ Island ถัดไป
            island_id += 1

        num_islands = island_id - 1

        # อัปเดต mesh ให้ระบบจำ Tag ได้ (เซฟข้อมูลลง Object)
        bmesh.update_edit_mesh(me)

        # ==========================================
        # 3. วนลูปการทำงานทีละ Island (เหมือนเดิม)
        # ==========================================
        for current_id in range(1, num_islands + 1):
            
            # ดึงข้อมูล BMesh ใหม่ทุกรอบลูป! (สำคัญมาก เพราะโค้ดข้างล่างมีการใช้ bpy.ops)
            bm = bmesh.from_edit_mesh(me)
            bm.faces.ensure_lookup_table()
            tag_layer = bm.faces.layers.int.get("temp_island_tag")
            
            bpy.ops.mesh.select_all(action='DESELECT')
            
            island_has_faces = False
            for f in bm.faces:
                if f[tag_layer] == current_id:
                    f.select = True
                    f[tag_layer] = 0  # ลบแท็กทิ้งเพื่อไม่ให้ Mesh ที่โดน Duplicate ติดแท็กไปด้วย
                    island_has_faces = True
                    
            bmesh.update_edit_mesh(me)
            
            if not island_has_faces:
                continue

            print(f"--- Processing Island {current_id}/{num_islands} ---")

            # ----------------------------------------------------
            # ส่วนโค้ดการทำงานหลักของคุณ (ทำงานกับ Island ที่ถูก Isolate ไว้แล้ว)
            # ----------------------------------------------------
            print(f"--- Processing Island {island_id}/{num_islands} ---")
            
            print("Find material index")
            material = duckx_tools.decal_ring_mat
            ob = bpy.context.active_object
            mat = False
            if material is not None:
                for slot_idx, slot in enumerate(ob.material_slots):
                    if slot.material == material:
                        print("Index Match")
                        ob.active_material_index = slot_idx
                        mat = True
                        break
                if mat == False:
                    print("Add material to slot and assign to object")
                    ob.data.materials.append(material)
                    if material is not None:
                        mat_found = False
                        for slot_idx, slot in enumerate(ob.material_slots):
                            if slot.material == material:
                                print("Index Match")
                                ob.active_material_index = slot_idx
                                mat_found = True
                                break
                        if not mat_found:
                            print("Add material to slot and assign to object")
                            ob.data.materials.append(material)
                            ob.active_material_index = len(ob.material_slots) - 1  
                else:
                    print("Material not found")
                    self.report({"INFO"}, "Material not found")
            else:
                print("Material not found")
                self.report({"INFO"} ,"Material not found")
                
            bpy.ops.object.material_slot_assign()

            faces_a = []
            for face in bm.faces:
                if face.select:
                    faces_a.append(face)

            #Find Oreint
            bpy.ops.mesh.select_more()
            
            face_data = []
            for face in bm.faces:
                if face.select:
                    area = face.calc_area()
                    face_data.append([face, area])
            face_data = sorted(face_data, key=lambda x: x[1], reverse=True)
            bpy.ops.mesh.select_all(action='DESELECT')
            
            for index in range(len(face_data)):
                if self.orient < len(face_data):
                    if index == self.orient:
                        print(face_data[index])
                        face_data[index][0].select = True
                else:
                    face_data[0][0].select = True    
                
            bpy.ops.duckx_tools.orienfromselect()
            bpy.ops.mesh.select_all(action='DESELECT')

            for face in faces_a:
                face.select = True
                
            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='EDGE')
            bpy.ops.mesh.mark_sharp()
            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='FACE')
            bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=0)
            func_core.move_selected_uv_island(-2, 0.5)
            
            #Create Ring
            bpy.ops.mesh.duplicate_move(MESH_OT_duplicate={"mode":1}, TRANSFORM_OT_translate={"value":(0, 0, 0), "orient_type":'GLOBAL', "orient_matrix":((0, 0, 0), (0, 0, 0), (0, 0, 0)), "orient_matrix_type":'GLOBAL'})
            bpy.ops.transform.translate(value=(decalStart), orient_type='Face')
            
            faces_a.clear()
            for face in bm.faces:
                if face.select:
                    faces_a.append(face)
            
            bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value":(decalEnd), "orient_type":'Face',})
            bpy.ops.mesh.delete(type='FACE')

            for face in faces_a:
                face.select = True
            
            bpy.ops.duckx_tools.invert_in_loose_parts()
            bpy.ops.mesh.duplicate_move(MESH_OT_duplicate={"mode":1}, TRANSFORM_OT_translate={"value":(0, 0, 0), "orient_type":'GLOBAL', "orient_matrix":((0, 0, 0), (0, 0, 0), (0, 0, 0)), "orient_matrix_type":'GLOBAL'})
            
            faces_b = []
            for face in bm.faces:
                if face.select:
                    faces_b.append(face)
            
            bpy.ops.mesh.normals_make_consistent(inside=False)
            bpy.ops.transform.shrink_fatten(value=self.offset, use_even_offset=True, mirror=True)
            bpy.ops.mesh.select_all(action='DESELECT')

            for face in faces_a:
                face.select = True
            
            bpy.ops.mesh.select_linked(delimit={'NORMAL'})
            bpy.ops.mesh.select_more()
            bpy.ops.mesh.select_linked(delimit={'NORMAL'})
            bpy.ops.mesh.select_more()
            bpy.ops.mesh.select_linked(delimit={'NORMAL'})
            bpy.ops.mesh.select_more()
            bpy.ops.mesh.delete(type='FACE')

            #Mark Seam
            bpy.ops.mesh.select_all(action='DESELECT')
            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='EDGE')
            
            seam_found = False
            for face in faces_b:
                for edge in face.edges:
                    if len(edge.link_faces) == 2:
                        edge.seam  = True
                        seam_found = True
                        break
                if seam_found:
                    break  

            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='FACE')
            for face in faces_b:
                face.select = True

            #Unwarp UV
            bpy.ops.uv.unwrap(method='ANGLE_BASED')
            func_core.move_selected_uv_island(2, 0.5)
            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='EDGE')
            bpy.ops.mesh.mark_sharp()
            bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='FACE')

            # อัปเดต Mesh ท้ายลูป เพื่อเซฟการเปลี่ยนแปลง และเตรียมส่งต่อให้รอบถัดไป
            bmesh.update_edit_mesh(me)

        # ==========================================
        # 4. ลบ Layer ชั่วคราวทิ้งหลังทำงานเสร็จสมบูรณ์
        # ==========================================
        bm = bmesh.from_edit_mesh(me)
        tag_layer = bm.faces.layers.int.get("temp_island_tag")
        if tag_layer:
            bm.faces.layers.int.remove(tag_layer)
        bmesh.update_edit_mesh(me)


        return {'FINISHED'}
    
class VIEW3D_PT_Duckx_DecalsTools(Panel):
    bl_idname = "VIEW3D_PT_decals_panel"
    bl_label = "Decals Tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "🦆"

    @classmethod
    def poll(cls, context):
        return context.scene.duckx_tools.decals_panel
    
    def draw(self, context):
        scene = context.scene
        duckx_tools = scene.duckx_tools 

        layout = self.layout
        box = layout.box()
        row = box.row()
        row.label(text = "Ring", icon_value=iconLib("decal_ring"))
        row.prop(duckx_tools, "decal_ring_set", text="", icon="PREFERENCES")
        if duckx_tools.decal_ring_set != False:
            row = box.row()
        row = box.row(align=True)
        row.scale_y = 1.5
        row.scale_x = 5
        row.alignment = "CENTER"
        row.operator("duckx_tools.decal_ring", text="", icon_value=iconLib("giz_X")).decalAxis = "X"
        row.operator("duckx_tools.decal_ring", text="", icon_value=iconLib("giz_Y")).decalAxis = "Y"
        row.operator("duckx_tools.decal_ring", text="", icon_value=iconLib("giz_Z")).decalAxis = "Z"
        row = box.row(align=True)
        row.operator("duckx_tools.uv_position_random", text="Random X").action = "x"
        row.operator("duckx_tools.uv_position_random", text="Random Y").action = "y"
    
def register():
    bpy.utils.register_class(Duckx_OT_DecalRing)
    bpy.utils.register_class(VIEW3D_PT_Duckx_DecalsTools)

        
    
def unregister():
    bpy.utils.unregister_class(Duckx_OT_DecalRing)
    bpy.utils.unregister_class(VIEW3D_PT_Duckx_DecalsTools)

