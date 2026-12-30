import bpy, sys, json, math, os, subprocess
from mathutils import Vector
args=sys.argv[sys.argv.index("--")+1:]
plan=json.load(open(args[0],encoding="utf8")); out=args[1]
os.makedirs(out,exist_ok=True)
def clear():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
def mat(name,color,metal=0,rough=.55):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.metallic=metal; m.roughness=rough; m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF'); b.inputs['Base Color'].default_value=(*color,1); b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal
    return m
skin=mat("warm skin",(0.95,.55,.32)); red=mat("red shirt",(.85,.06,.08)); blue=mat("blue trousers",(.04,.15,.55)); black=mat("hair",(.025,.018,.035)); white=mat("eyes",(.98,.98,.9)); dark=mat("pupils",(.01,.01,.02)); gold=mat("gold",(.95,.55,.05),.2); green=mat("green",(.08,.42,.16)); wall=mat("warm walls",(.9,.25,.08)); night=mat("night",(.025,.04,.16)); floor=mat("floor",(.16,.18,.28))
def cube(name,loc,scale,ma,bev=.12):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object;o.name=name;o.dimensions=scale; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(ma)
    if bev:
        mod=o.modifiers.new("soft toy edges","BEVEL");mod.width=bev;mod.segments=3;o.modifiers.new("weighted normals","WEIGHTED_NORMAL")
    return o
def ball(name,loc,scale,ma):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale;o.data.materials.append(ma);bpy.ops.object.shade_smooth();return o
def character(x=0):
    # stylized friendly toy-like figure facing camera (-Y)
    cube("torso",(x,0,1.55),(.85,.48,1.05),red)
    ball("head",(x,-.02,2.45),(.58,.48,.62),skin)
    ball("hair",(x,.0,2.85),(.59,.48,.28),black)
    for dx in [-.22,.22]:
        ball("eye",(x+dx,-.445,2.53),(.105,.055,.14),white)
        ball("pupil",(x+dx,-.495,2.52),(.045,.025,.07),dark)
    ball("nose",(x,-.5,2.36),(.07,.06,.08),skin)
    ball("mouth",(x,-.49,2.22),(.10,.025,.045),dark)
    for dx in [-.22,.22]:
        cube("leg",(x+dx,-.01,.65),(.24,.28,.8),blue)
        ball("shoe",(x+dx,-.18,.18),(.23,.34,.14),black)
    for dx in [-.55,.55]:
        cube("arm",(x+dx,0,1.6),(.22,.28,.85),skin)
    # return animatable parts by name
    return [o for o in bpy.context.scene.objects if o.name in ["torso","head","arm","leg"]]
def setup(env):
    world=bpy.context.scene.world or bpy.data.worlds.new("World");bpy.context.scene.world=world;world.color=(.04,.04,.04)
    cube("ground",(0,0,-.12),(16,16,.2),floor)
    if env=="night":
        ball("moon",(3,3,6),(.65,.65,.65),white)
        for x in [-4,-2,2,4]:
            cube("tree trunk",(x,2,1),(.3,.3,2),gold);ball("tree top",(x,2,2.3),(.9,.8,1.1),green)
    else:
        cube("back wall",(0,3,2.7),(12,.3,6),wall)
        for x in [-4,-2,0,2,4]: cube("window",(x,2.8,3),(.8,.08,1.5),night,.03)
        for x in [-5,5]: cube("side wall",(x,0,2.7),(.25,6,6),gold)
def light_camera():
    bpy.ops.object.light_add(type='AREA',location=(0,-5,7));l=bpy.context.object;l.data.energy=1100;l.data.shape='DISK';l.data.size=7
    bpy.ops.object.camera_add(location=(0,-10,3.1));cam=bpy.context.object;cam.rotation_euler=(math.radians(78),0,0);cam.data.lens=48;bpy.context.scene.camera=cam
    # aim camera at character chest
    direction=Vector((0,0,1.5))-cam.location;cam.rotation_euler=direction.to_track_quat('-Z','Y').to_euler()
def animate(action,dur):
    # animate head and arms in a simple repeating gesture; walk is a gentle bob
    head=("head","hair","eye","pupil","nose","mouth")
    for o in bpy.context.scene.objects:
        part=o.name.split(".")[0]
        if part in head or part=="arm":
            base=o.location.copy()
            for f in [1,12,24,36,48]:
                o.location=base.copy(); up=f in [12,36]
                if part in head and up: o.location.z+=.12 if action=="surprise" else .04
                if part=="arm":
                    deg=0
                    if action=="point": deg=-35 if up else 0
                    if action=="run": deg=25 if up else -25
                    if action=="talk": deg=8 if up else 0
                    o.rotation_euler[1]=math.radians(deg)
                o.keyframe_insert(data_path="location",frame=f);o.keyframe_insert(data_path="rotation_euler",frame=f)
def render_clip(i,item):
    clear(); setup(item["environment"])
    character(0)
    # supporting character in selected beats
    if i%3==1:
        old=red; character(-1.7)
    light_camera();animate(item["action"],item["duration"])
    scene=bpy.context.scene
    scene.render.engine='CYCLES'; scene.cycles.device='CPU'
    scene.cycles.samples=8; scene.cycles.use_denoising=False
    scene.render.resolution_x=540;scene.render.resolution_y=960;scene.render.resolution_percentage=100
    scene.render.fps=20;scene.frame_start=1;scene.frame_end=min(48,item["frames"])
    scene.render.image_settings.file_format='PNG';scene.render.filepath=os.path.join(out,f"frame_{i:03d}_")
    scene.camera.data.lens=48
    bpy.ops.render.render(animation=True)
    # encode this scene's frames
    pattern=os.path.join(out,f"frame_{i:03d}_%04d.png")
    clip=os.path.join(out,f"clip_{i:03d}.mp4")
    subprocess.run(["ffmpeg","-y","-stream_loop","-1","-framerate","20","-i",pattern,"-frames:v",str(item["frames"]),"-vf","scale=1080:1920","-c:v","libx264","-pix_fmt","yuv420p","-preset","ultrafast",clip],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for p in __import__('glob').glob(os.path.join(out,f"frame_{i:03d}_*.png")): os.remove(p)
for i,item in enumerate(plan):
    render_clip(i,item)
