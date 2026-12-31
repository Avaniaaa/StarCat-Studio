"""星辉猫娘 | Star Cat Studio    Blender 5.3
在脚本编辑器按 Alt + P，返回布局，点右侧「星辉」。若侧栏收起，在 3D 视图内按 N。
仅注册当前 Blender 会话的工具，无安装、联网或文件写入。
内嵌模型和动作不依赖面板自动运行。
"""
import bpy
from bpy.props import EnumProperty,StringProperty,BoolProperty
from bpy.types import Panel,Operator
import types as _types
def _module(name,source):
    module=_types.ModuleType(name)
    module.__dict__.update({k:globals()[k] for k in ("sc_body","sc_dynamics") if k in globals()})
    exec(compile(source,"<Star Cat / "+name+">","exec"),module.__dict__)
    return module
sc_body=_module("sc_body", r'''
"""Star Cat • FK / IK body, based on our White Dragon Studio 2.6 controls.
Distances are in metres. Design space for this rig is the Star Cat registration chart.
A fitted shoulder, arm, palm, knee and heel use the relaxed front and profile reference.
"""
import bpy
from math import sin, cos, atan2, pi, radians, isfinite, tan
from mathutils import Matrix, Vector as V

UNIT=.00064
FLOOR=2546.
RIG='Star Cat Rig'
SUFFIX=('.L','.R')
DIGITS=('Index','Middle','Ring','Little','Thumb')
J={
 'pelvis':(0,321,1160),'spine':(0,314,989),'chest':(0,338,841),
 'neck':(0,371,641),'head':(0,374,545),'crown':(0,388,208),
 'clavicle':(38,382,665),'upper_arm':(142,393,703),'forearm':(231,429,986),
 'hand':(337,419,1292),'palm':(352,416,1390),
 'thigh.L':(72,318,1195),'thigh.R':(-72,318,1195),
 'shin.L':(77,273,1690),'shin.R':(-77,273,1690),
 'foot.L':(87,300,2330),'foot.R':(-87,300,2330)}
YAW={'.L':0.,'.R':0.}
def world(x,y,row):
    return V((x*UNIT,(y-388)*UNIT,(FLOOR-row)*UNIT))

def _suffix(s):
    if s in (1, '.L', 'L'): return '.L'
    if s in (-1, '.R', 'R'): return '.R'
    raise ValueError('Expected .L or .R')

def _side(s):
    return 1 if _suffix(s)=='.L' else -1

def joint(name, side=None):
    """Joint position in Blender world space."""
    if side is None: return world(*J[name])
    lab=_suffix(side)
    if name+lab in J: return world(*J[name+lab])
    x,y,z=J[name]
    return world(_side(side)*x,y,z)

def sole(side, q, row):
    lab=_suffix(side)
    x,y,_=J['foot'+lab]
    return world(x+q*sin(YAW[lab]),y-q*cos(YAW[lab]),row)

def _smooth(a,b,x):
    t=min(1.,max(0.,(x-a)/(b-a)))
    return t*t*(3.-2.*t)

def _pair(first, second, t):
    if t<=0.:return {first:1.}
    if t>=1.:return {second:1.}
    return {first:1.-t,second:t}

def torso_weights(p):
    """Cloth and skin share the neck socket, shoulder line, waist and hip seams."""
    x=abs(p[0])/UNIT
    h=FLOOR-p[2]/UNIT
    if h<575:
        return _pair('DEF-head','DEF-neck',_smooth(534.,578.,h))
    if h<780:
        shoulder=_smooth(43,121,x)*_smooth(778,695,h)*_smooth(621,651,h)
        out=_pair('DEF-neck','DEF-chest',_smooth(587,646,h+max(0.,x-36)*.27))
        if not shoulder:return out
        out={name:v*(1.-shoulder) for name,v in out.items() if v*(1.-shoulder)>1.e-8}
        out['DEF-clavicle'+('.L' if p[0]>0 else '.R')]=shoulder
        return out
    if h<927:return _pair('DEF-chest','DEF-spine',_smooth(817,925,h))
    return _pair('DEF-spine','DEF-pelvis',_smooth(948,1060,h))

def _bisect(a,b,c):
    return ((b-a).normalized()+(c-b).normalized()).normalized()

def _limb_axes():
    axes={}
    for lab in SUFFIX:
        a,b,c,d=(joint(n,lab) for n in ('upper_arm','forearm','hand','palm'))
        e,f,g=(joint(n,lab) for n in ('thigh','shin','foot'))
        axes[lab]=(b,_bisect(a,b,c),c,_bisect(b,c,d),f,_bisect(e,f,g),g,V((sin(YAW[lab]),-cos(YAW[lab]),0.)))
    return axes
_AXES=_limb_axes()

def _wrist_weights(p,lab):
    _,_,w,axis,*_=_AXES[lab]
    t=(V(p)-w).dot(axis)/UNIT
    if t<0:
        return _pair('DEF-forearm'+lab,'DEF-wrist'+lab,_smooth(-78,-12,t))
    return _pair('DEF-wrist'+lab,'DEF-hand'+lab,_smooth(8,46,t))

def arm_weights(p,side):
    """Continuous across the two elbow loops and hidden wrist seam."""
    lab=_suffix(side)
    h=FLOOR-p[2]/UNIT
    if h<811:
        # Keep the rounded cap mobile. A locked top ring folds back at
        # shoulder height and reveals a false crease above the sleeve.
        t=.56+.44*_smooth(642.,793.,h)
        base=torso_weights(p)
        out={name:amt*(1.-t) for name,amt in base.items() if amt*(1.-t)>1e-7}
        if t>1e-7:out['DEF-upper_arm'+lab]=t
        return out
    if h>1174: return _wrist_weights(p,lab)
    elbow,axis,*_=_AXES[lab]
    return _pair('DEF-upper_arm'+lab,'DEF-forearm'+lab,_smooth(-53,53,(V(p)-elbow).dot(axis)/UNIT))

def _foot_weights(p,lab):
    *_,ankle,axis=_AXES[lab]
    q=(V(p)-ankle).dot(axis)/UNIT
    return _pair('DEF-foot'+lab,'DEF-toe'+lab,_smooth(36,182,q))

def leg_weights(p,side):
    lab=_suffix(side)
    h=FLOOR-p[2]/UNIT
    if h<1330:
        return _pair('DEF-pelvis','DEF-thigh'+lab,_smooth(1127,1314,h))
    if h<2190:
        *_,knee,axis,a,f=_AXES[lab]
        return _pair('DEF-thigh'+lab,'DEF-shin'+lab,_smooth(-82,82,(V(p)-knee).dot(axis)/UNIT))
    if h<2260:return {'DEF-shin'+lab:1.}
    base=_foot_weights(p,lab)
    if h<2370:
        t=_smooth(2260,2370,h)
        return {'DEF-shin'+lab:1-t,**{name:w*t for name,w in base.items()}}
    return base


def _hinge_frames():
    frames={}
    for lab in SUFFIX:
        for arm,chain in ((True,('upper_arm','forearm','hand')),(False,('thigh','shin','foot'))):
            a,b,c=[joint(j,lab) for j in chain]
            before=(b-a).normalized()
            after=(c-b).normalized()
            along=(after+before).normalized()
            inside=(after-before).normalized()
            frames[arm,lab]=(b,along,inside,along.cross(inside),before.angle(after),
                             'DEF-'+chain[0]+lab,'DEF-'+chain[1]+lab)
    return frames

_HINGES=_hinge_frames()

def _joint_weights(p,lab,arm):
    """Reserve part of the inner fold for two native corrective bones.

    Each helper initially follows its original segment. At a deep bend it
    follows the opposite segment. The unchanged outer skin holds its volume.
    """
    original=(arm_weights if arm else leg_weights)(p,lab)
    pivot,along,inside,cross,angle,upper,lower=_HINGES[arm,lab]
    local=(p-pivot)/UNIT
    t=local.dot(along)
    z=abs(t)
    far=114. if arm else 260.
    if z>=far or z<.0001 or (not arm and t<=-148.):return original
    side=local.dot(cross)
    radius=local.dot(inside)
    size=1.24 if arm else 2.04
    phase=_smooth(-43.,43.,t)
    # Bias the calf a little further from the garter. The side margin
    # protects against axial roll when the elbow or knee is already bent.
    maximum=radians(146. if arm else 135.+4.*phase)
    pad=2.2 if arm else 1.6+.4*phase
    radius+=pad*size+(.24 if arm else .21)*side*side/(27.*size)
    if radius<=0.:return original

    # In a two-bone DQ blend, tan(quarter angle) scales with signed
    # influence. Bound the rotation by the angle to the inner crease.
    limit=tan(.5*atan2(z,radius))/tan(.25*(maximum-angle))
    old=original.get(lower,0.)
    distance=abs(old*2.-1.)
    smooth=.075*z/(z+10.*size)
    if not arm:smooth+=.13*_smooth(126.,215.,t)
    overlap=max(0.,smooth-abs(distance-limit))
    bounded=max(0.,min(distance,limit)-overlap*overlap/(4.*smooth))
    fade=_smooth(far,far-14.*size,z)
    # Keep the upper leg rigid underneath the fitted silver garter.
    if not arm and t<0.:fade*=1.-(-t/148.)**3.1
    transfer=.5*(distance-bounded)*fade
    if transfer<1.e-6:return original
    donor=lower if t>0. else upper
    if donor not in original:return original
    layer='DEF-fold-'+('B-' if t>0. else 'A-')+('Elbow' if arm else 'Knee')+lab
    original[donor]-=transfer
    original[layer]=transfer
    return original

def sleeve_weights(p,lab):
    """A wider DQ transition over the inside of the bent bell than on skin.

    The polar sweep is monotone along an inner shell. Limiting a fixed
    linear blend to the skin radius would fold both layers at a high elbow.
    """
    pivot,axis,inner,side,angle,upper,lower=_HINGES[True,lab]
    v=(V(p)-pivot)/UNIT
    x=v.dot(axis);r=v.dot(inner)
    arc=atan2(x,max(10.,r))
    t=max(-1.,min(1.,arc/radians(64.)))
    phase=.5+.5*tan(t*radians(16.))/tan(radians(16.))
    factor=_smooth(-4.,40.,r)
    w=factor*phase+(1-factor)*_smooth(-75.,75.,x)
    return _pair(upper,lower,w)

def _fold_layer(rig,arm,lab,copier):
    # Both reference bones have the same orientation in rest space.
    # Measure the relative motion of the solved limb, after FK/IK mixing.
    key=('Elbow' if arm else 'Knee')+lab
    anchor='MCH-reference-'+key
    lower='DEF-'+('forearm' if arm else 'shin')+lab
    start=radians(87. if arm else 76.)
    stop=radians(116. if arm else 118.)
    for side,goal in (('A-',lower),('B-',anchor)):
        con=copier('DEF-fold-'+side+key,goal,0.)
        d=con.driver_add('influence').driver
        d.type='SCRIPTED'
        var=d.variables.new()
        var.name='flex'
        var.type='ROTATION_DIFF'
        for bone,target in zip((anchor,lower),var.targets):
            target.id=rig
            target.bone_target=bone
            target.transform_space='WORLD_SPACE'
        d.expression=f'smoothstep({start},{stop},flex)'

def skin(ob,rig,weights,preserve=True):
    """Bind one mesh without applying its existing modifiers or altering topology.

    weights is an ordered sequence of dictionaries keyed by deform-bone name.
    Existing non-deform selection groups and all keys are retained.
    """
    groups={}
    n=len(ob.data.vertices)
    if len(weights)!=n:raise ValueError('Wrong vertex count for '+ob.name)
    if any(m.type=='ARMATURE' for m in ob.modifiers):raise ValueError('Already rigged '+ob.name)
    for i,row in enumerate(weights):
        total=sum(row.values())
        if total<=1.e-12 or not isfinite(total):raise ValueError((ob.name,i,row))
        for name,w in row.items():
            if w<-.00000001:raise ValueError((ob.name,i,row))
            if w<=0:continue
            groups.setdefault(name,{}).setdefault(float(w)/total,[]).append(i)
    old=ob.vertex_groups.active_index
    had=bool(ob.vertex_groups)
    for name,bins in groups.items():
        b=rig.data.bones.get(name)
        if b is None or not b.use_deform:raise ValueError('Missing deform bone '+name+' on '+ob.name)
        if ob.vertex_groups.get(name):raise ValueError('Existing group '+name+' on '+ob.name)
        g=ob.vertex_groups.new(name=name)
        for weight,indices in bins.items():
            g.add(indices,weight,'REPLACE')
    if had:ob.vertex_groups.active_index=old
    mod=ob.modifiers.new('Rig • skin','ARMATURE')
    mod.object=rig
    mod.use_vertex_groups=True
    mod.use_bone_envelopes=False
    mod.use_deform_preserve_volume=preserve
    mod.show_expanded=False
    if len(ob.modifiers)>1:ob.modifiers.move(ob.modifiers.find(mod.name),0)
    return mod


# Bone families are intentionally stable. Custom properties with the same side
# suffix remain keyable even when the corresponding control has been hidden.
_CTRLS=('Body','Arms FK','Arms IK','Legs FK','Legs IK','Fingers')
_MECH='Mechanism • Body'
_DEFORM='Deform • Body'
_FWD=V((0.,-1.,0.))
_UP=V((0.,0.,1.))

def _hand_rings(lab):
    ob=bpy.data.objects['Hand • continuous web'+lab]
    points=[ob.matrix_world@v.co for v in ob.data.vertices]
    # The first ring of each selection shares web vertices with the palm.
    # Each distal group then proceeds in eleven complete rings.
    out={}
    for digit in DIGITS:
        group=ob.vertex_groups[digit].index
        ids=[v.index for v in ob.data.vertices if any(g.group==group and g.weight>.5 for g in v.groups)]
        if len(ids)!=192 or ids[-1]-ids[16]!=175:raise ValueError('Recheck the digit topology of '+ob.name)
        rows=[ids[j:j+16] for j in range(0,192,16)]
        mids=[sum((points[i] for i in row),V())/16. for row in rows]
        out[digit]=(rows,mids)
    return out

def _property(rig,name,default,lo,hi,tip):
    rig[name]=float(default)
    rig.id_properties_ui(name).update(min=float(lo),max=float(hi),default=float(default),description=tip)

def _drive(owner,path,rig,props,expr,index=None):
    f=owner.driver_add(path) if index is None else owner.driver_add(path,index)
    d=f.driver
    d.type='SCRIPTED'
    for short,name in props.items():
        var=d.variables.new()
        var.type='SINGLE_PROP'
        var.name=short
        var.targets[0].id=rig
        var.targets[0].data_path='["'+name+'"]'
    d.expression=expr
    return f

def _declare(rig):
    for lab in SUFFIX:
        _property(rig,'IK Arm'+lab,0.,0.,1.,'Zero follows the three FK arm controls. One reaches the wrist target and elbow pole.')
        _property(rig,'IK Leg'+lab,1.,0.,1.,'One holds the planted ankle and knee pole. Zero follows the FK thigh, shin and foot.')
        _property(rig,'Heel lift'+lab,0.,0.,1.,'Pivot the heel up around the front of a planted shoe, retaining toe contact in IK.')
        _property(rig,'Curl'+lab,0.,-.25,1.,'Close the fingers together. Use Fingers to adjust individual joints.')
        _property(rig,'Spread'+lab,0.,-.11,1.,'Fan the fingers from the knuckles.')
        _property(rig,'Thumb'+lab,0.,-.45,1.,'Oppose the thumb across the palm in addition to Curl.')
        for segment in ('Arm','Forearm','Thigh','Shin'):
            _property(rig,segment+' roll'+lab,0.,-180.,180.,'Axial IK twist in degrees. A matched FK pose may need this compensation.')

class _Plan:
    def __init__(self,rig,hands):
        self.rig=rig
        self.hands=hands
        self.sets={}
        self.flags={}
        self.limbs=[]
        self.digits=[]
        for name in (*_CTRLS,_MECH,_DEFORM):
            c=rig.data.collections.new(name)
            c.is_visible=name not in (_MECH,_DEFORM,'Fingers')
            self.sets[name]=c
    def bone(self,name,a,b,parent=None,up=None,group=None,connected=False):
        if not group:
            group=_DEFORM if name.startswith('DEF-') else _MECH
        if (a-b).length<.0001:raise ValueError(name)
        bones=self.rig.data.edit_bones
        bone=bones.new(name)
        if bone.name!=name:raise ValueError('Duplicate or truncated '+name)
        bone.head=a;bone.tail=b;bone.roll=0.
        if up is not None:bone.align_roll(up)
        if parent:
            bone.parent=bones[parent]
            if connected:
                if (a-bone.parent.tail).length>1.e-5:raise ValueError('Discontinuous '+name)
                bone.use_connect=True
        bone.use_deform=group==_DEFORM
        bone.head_radius=min((b-a).length*.1,.011)
        bone.tail_radius=bone.head_radius*.75
        self.sets[group].assign(bone)
        self.flags[name]=group
        return name

    def frame(self):
        self.bone('Root',V(),V((0.,.22,0.)),None,_UP,'Body')
        hips=joint('pelvis')
        self.bone('Hips',hips,hips+V((0,.105,0)),'Root',_UP,'Body')
        self.bone('DEF-pelvis',hips,joint('spine'),'Hips',_FWD)
        for name,a,b,parent in [('Spine','spine','chest','Hips'),('Chest','chest','neck','Spine'),
                                ('Neck','neck','head','Chest'),('Head','head','crown','Neck')]:
            self.bone(name,joint(a),joint(b),parent,_FWD,'Body')
            self.bone('DEF-'+a,joint(a),joint(b),name,_FWD)
        for lab in SUFFIX:
            a=joint('clavicle',lab); b=joint('upper_arm',lab)
            self.bone('Shoulder'+lab,a,b,'Chest',_UP,'Body')
            self.bone('DEF-clavicle'+lab,a,b,'Shoulder'+lab,_UP)
            self.limb(lab,True)
            self.limb(lab,False)
            self.fingers(lab)

    def limb(self,lab,arm):
        if arm:
            family='Arm'
            ctrl=['Upper arm','Forearm','Hand']
            anatomy=['upper_arm','forearm','hand']
            base='Shoulder'+lab
            source='DEF-clavicle'+lab
            positions=[joint(k,lab) for k in anatomy+['palm']]
            pole='Elbow'+lab
        else:
            family='Leg'
            ctrl=['Thigh','Shin','Foot']
            anatomy=['thigh','shin','foot']
            base='Hips'
            source='DEF-pelvis'
            positions=[joint(k,lab) for k in anatomy]+[sole(lab,135,2544)]
            pole='Knee'+lab
        a,b,c,d=positions
        fk=[k+lab for k in ctrl]
        deform=['DEF-'+k+lab for k in anatomy]
        mechanism=['MCH-ik-'+k+lab for k in anatomy]
        # Pole at the projection of the fitted elbow or knee onto its bend plane.
        chord=(c-a).normalized()
        offset=(b-a)-chord.dot(b-a)*chord
        if offset.length<1.e-4:raise ValueError('Collinear rest chain '+family+lab)
        pivot=offset.normalized()
        # A positive FK X flex follows the measured rest bend.
        up=[-pivot,-pivot,_FWD if arm else V((0.,-1.,.4))]
        for i in range(3):
            head,tail=positions[i:i+2]
            self.bone(fk[i],head,tail,fk[i-1] if i else base,up[i],family+'s FK',bool(i))
            self.bone(mechanism[i],head,tail,mechanism[i-1] if i else base,up[i],connected=bool(i))
            self.bone(deform[i],head,tail,deform[i-1] if i else source,up[i],connected=bool(i))
        for i in (0,1):
            self.bone('MCH-roll-'+anatomy[i]+lab,positions[i],positions[i+1],mechanism[i],up[i])

        ref=self.bone('MCH-reference-'+pole,b,c,deform[0],up[1])
        self.bone('DEF-fold-A-'+pole,b,c,ref,up[1])
        self.bone('DEF-fold-B-'+pole,b,c,deform[1],up[1])
        target=family+' IK'+lab
        self.bone(target,c,c+V((0,.077,0)),'Root',_UP,family+'s IK')
        pole_at=b+pivot*(.30 if arm else .43)
        self.bone(pole,pole_at,pole_at+V((0,.057,0)),'Root',_UP,family+'s IK')
        holder=target
        if arm:
            self.bone('DEF-wrist'+lab,c,d,deform[1],up[2])
        else:
            # While the ankle arcs around the toe support, cancel that
            # rotation on the front of the shoe. The user can add toe FK.
            tip=sole(lab,200,2544)
            holder=self.bone('MCH-heel'+lab,d,tip,target,-_UP)
            counter=self.bone('MCH-ball'+lab,d,tip,deform[2],-_UP)
            self.bone('Toes'+lab,d,tip,counter,-_UP,'Body')
            self.bone('DEF-toe'+lab,d,tip,'Toes'+lab,-_UP)
        effector=self.bone('MCH-goal-'+family+lab,c,d,holder,up[2])
        self.limbs.append((family,lab,fk,deform,mechanism,target,pole,effector))

    def fingers(self,lab):
        for digit in DIGITS:
            rows,mids=self.hands[lab][digit]
            is_thumb=digit=='Thumb'
            hinges=[mids[i] for i in ((0,3,6,11) if is_thumb else (0,4,7,11))]
            towards=V((-.85*_side(lab),.48,-.08)) if not is_thumb else V((-.34*_side(lab),.92,-.1))
            parent='DEF-hand'+lab
            for i,(a,b) in enumerate(zip(hinges,hinges[1:])):
                name=digit+' '+str(i+1)+lab
                mech=self.bone('MCH-'+name,a,b,parent,towards)
                parent=self.bone(name,a,b,mech,towards,'Fingers')
                self.bone('DEF-'+name,a,b,parent,towards)
                self.digits.append((lab,digit,i,mech))

    def _copy(self,owner,target,weight=1.):
        con=self.rig.pose.bones[owner].constraints.new('COPY_ROTATION')
        con.name='Follow • '+target
        con.target=self.rig;con.subtarget=target
        con.target_space=con.owner_space='POSE'
        con.mix_mode='REPLACE';con.influence=weight
        return con

    def setup(self):
        rig=self.rig
        pose=rig.pose.bones
        for p in pose:
            group=self.flags[p.name]
            p.rotation_mode='XYZ'
            p.lock_scale=(True,True,True)
            p.lock_location=(True,True,True)
            if p.name in ('Root','Hips') or p.name.startswith(('Arm IK','Leg IK','Elbow','Knee')):
                p.lock_location=(False,False,False)
            if p.name.startswith(('Elbow','Knee')):
                p.lock_rotation=(True,True,True)
            if group in (_DEFORM,_MECH):p.bone.hide_select=True
        for family,lab,fk,deform,mechanism,target,pole,effector in self.limbs:
            _fold_layer(rig,family=='Arm',lab,self._copy)
            key='IK '+family+lab
            for name in fk:_drive(pose[name],'hide',rig,{'ik':key},'ik >= 0.99999')
            for name in (target,pole):_drive(pose[name],'hide',rig,{'ik':key},'ik <= 0.00001')
            link=pose[mechanism[1]]
            con=link.constraints.new('IK')
            con.name='Reach • '+family+lab
            con.target=rig;con.subtarget=effector
            con.pole_target=rig;con.pole_subtarget=pole
            con.pole_angle=-pi/2
            con.chain_count=2;con.iterations=160
            con.use_stretch=False
            link.lock_ik_y=link.lock_ik_z=True
            for name in mechanism:pose[name].ik_stretch=0.
            self._copy(mechanism[2],effector)
            for i,n in enumerate(deform):
                self._copy(n,fk[i])
                transfer=mechanism[i]
                if i<2:
                    transfer=mechanism[i].replace('MCH-ik-','MCH-roll-')
                    prop=(('Arm','Forearm') if family=='Arm' else ('Thigh','Shin'))[i]+' roll'+lab
                    _drive(pose[transfer],'rotation_euler',rig,{'roll':prop},'roll*0.017453292519943295',1)
                follow=self._copy(n,transfer)
                _drive(follow,'influence',rig,{'ik':key},'ik')
            if family=='Arm':
                self._copy('DEF-wrist'+lab,deform[2],.5)
            else:
                lift='Heel lift'+lab
                _drive(pose['MCH-heel'+lab],'rotation_euler',rig,{'a':lift},'a*0.3839724354',0)
                _drive(pose['MCH-ball'+lab],'rotation_euler',rig,{'a':lift,'ik':key},'-ik*a*0.3839724354',0)
        for lab,digit,i,mech in self.digits:
            d=pose[mech]
            if digit=='Thumb':
                # Arc around the closing fingers before opposing. Straight
                # Euler interpolation here drives the nail through the index.
                inputs={'c':'Curl'+lab,'a':'Thumb'+lab}
                closed=(22.,18.,40.)[i]
                bend=(-4.,-5.,-11.)[i]
                oppose=(22.,20.,23.)[i]
                offset=(0.,1.,6.)[i]
                def digit_driver(axis,end,arc,opp=0.,extra=0.):
                    scale=1 if axis==0 else _side(lab)
                    e,b,o,x=[radians(v*scale) for v in (end,4.*arc,opp,extra)]
                    # A relaxed negative curl extends the thumb without
                    # turning its web inside out against the palm.
                    opening=radians(12.) if axis==0 else 0.
                    expr=f'{e}*max(c,0)+{opening}*min(c,0)+{b}*max(c,0)*(1-c)+a*({o}*(1-max(c,0))*(1-max(c,0))+{x}*max(c,0))'
                    _drive(d,'rotation_euler',rig,inputs,expr,axis)
                digit_driver(0,closed,bend,oppose,offset)
                if i==0:
                    digit_driver(1,-16.,-5.)
                    digit_driver(2,35.,7.)
                if i==1:digit_driver(2,-3.,0.)
            else:
                closed=((66.,80.,51.),(59.,73.,48.),(53.,70.,45.),(53.,75.,49.))[DIGITS.index(digit)][i]
                _drive(d,'rotation_euler',rig,{'c':'Curl'+lab},f'{radians(closed)}*c',0)
                if i==0:
                    fan=(14.,4.,-6.,-18.)[DIGITS.index(digit)]*_side(lab)
                    _drive(d,'rotation_euler',rig,{'s':'Spread'+lab},f'{radians(fan)}*s',2)

def _skeleton(hands):
    if bpy.data.objects.get(RIG):raise ValueError('Use an unrigged source file')
    data=bpy.data.armatures.new(RIG)
    rig=bpy.data.objects.new(RIG,data)
    folder=bpy.data.collections.new('Motion • Body')
    bpy.context.scene.collection.children.link(folder)
    folder.objects.link(rig)
    rig.show_in_front=True
    data.display_type='OCTAHEDRAL'
    data.show_names=False
    rig.lock_scale=rig.lock_rotation=rig.lock_location=(True,True,True)
    _declare(rig)
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
    plan=_Plan(rig,hands)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        plan.frame()
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    plan.setup()
    bpy.context.view_layer.update()
    return rig

def skeleton():
    """Create the fitted Star Cat controls, without touching any character mesh."""
    return _skeleton({lab:_hand_rings(lab) for lab in SUFFIX})


def bone_parent(ob,rig,name):
    """Keep the channels of an existing mount and parent it at the bone's rest."""
    if ob.parent_type!='OBJECT':raise ValueError('Expected an object parent '+ob.name)
    old=ob.parent.matrix_world.copy() if ob.parent else Matrix.Identity(4)
    b=rig.data.bones[name]
    bind=rig.matrix_world@b.matrix_local@Matrix.Translation((0,b.length,0))
    inverse=bind.inverted()@old@ob.matrix_parent_inverse
    ob.parent=rig
    ob.parent_type='BONE'
    ob.parent_bone=name
    ob.matrix_parent_inverse=inverse

def _hand_skin(lab,rings,rig):
    hand=bpy.data.objects['Hand • continuous web'+lab]
    base='DEF-hand'+lab
    weights=[_wrist_weights(hand.matrix_world@v.co,lab) for v in hand.data.vertices]
    shared={}
    for digit in DIGITS:
        rows,mids=rings[digit]
        first,middle,last=['DEF-'+digit+' '+str(j)+lab for j in (1,2,3)]
        thumb=digit=='Thumb'
        phalanx=3 if thumb else 4
        distal=6 if thumb else 7
        def rowweight(j):
            if j<=1:
                return _pair(base,first,.85 if thumb else .89)
            if j<=phalanx+1:
                return _pair(first,middle,_smooth(phalanx-1.65,phalanx+1.65,j))
            return _pair(middle,last,_smooth(distal-2.15,distal+.73,j))
        for i in rows[0]:shared.setdefault(i,[]).append(first)
        for j,row in enumerate(rows[1:],1):
            for i in row:weights[i]=rowweight(j)
        nail=bpy.data.objects['Nail • '+digit+lab]
        if len(nail.data.vertices)!=72:raise ValueError('Check nail loop correspondence')
        start,stop=(6.22,10.14) if thumb else (6.70,10.02)
        coat=[]
        for t in (0.,.065,.19,.38,.63,.82,.94,1.):
            u=start+(stop-start)*t
            j=int(u)
            a,b=rowweight(j),rowweight(j+1)
            w={k:a.get(k,0)*(1.-(u-j))+b.get(k,0)*(u-j) for k in sorted(set(a)|set(b))}
            coat.extend([w]*9)
        skin(nail,rig,coat)
    for i,names in shared.items():
        s=.27 if len(names)>1 else .33
        weights[i]={base:1.-s,**{n:s/len(names) for n in names}}
    skin(hand,rig,weights)

# Wire controls are expressed in bind coordinates first and converted to the
# owner's local basis. Their appearance never enters the render collections.
def _widgets(rig):
    folder=bpy.data.collections.new('Body | Widgets')
    bpy.context.scene.collection.children.link(folder)
    folder.hide_render=True
    folder.hide_viewport=True
    hues={'mid':(.98,.77,.32),'.L':(.17,.72,.98),'.R':(1.,.34,.48),'fk':(.54,.84,.48)}
    for bone in rig.pose.bones:
        if not any(group.name in _CTRLS for group in bone.bone.collections):continue
        n=bone.name;lab=n[-2:] if n[-2:] in SUFFIX else None
        b=bone.bone
        mat=b.matrix_local
        basis=mat.to_3x3()
        inv=mat.inverted()
        head=b.head_local.copy();tip=b.tail_local.copy();body=tip-head
        x,y,z=map(V,basis.col)
        sx,sy,sz=V((1,0,0)),V((0,1,0)),V((0,0,1))
        points=[];lines=[]
        def trace(seq,loop=False):
            first=len(points)
            points.extend([inv@v for v in seq])
            lines.extend((i-1,i) for i in range(first+1,len(points)))
            if loop:lines.append((len(points)-1,first))
        def oval(center,u,v,seg=40):
            trace([center+u*cos(i*2*pi/seg)+v*sin(i*2*pi/seg) for i in range(seg)],True)
        def gem(center,u,v):
            trace([center+u,center+v,center-u,center-v],True)
        def brace(radius):
            for k in (-1.,1.):
                trace([head+y*b.length*.18+z*radius*k,head+y*b.length*.70+z*radius*k])
            oval(head+body*.18,x*radius,z*radius,16);oval(head+body*.7,x*radius,z*radius,16)
        def linejoint(size):
            center=head+body*.085
            for a,c in [(sx,sz),(sx,sy),(sy,sz)]:gem(center,a*size,c*size)
        width=1.6
        if n=='Root':
            oval(head,sx*.38,sy*.32,72)
            for row,outer in [(sx*.38,sy),(-sx*.38,sy),(-sy*.32,sx),(sy*.32,sx)]:
                normal=row.normalized()
                length=.086 if row.y<-.1 else .051
                trace([row-normal*.008-outer*.036,row+normal*length,row-normal*.008+outer*.036])
            width=2.0
        elif n in ('Hips','Spine','Chest','Neck','Head'):
            u,v,dy,dz={'Hips':(.159,.147,0,0),'Spine':(.111,.131,-.005,.04),
                       'Chest':(.149,.144,-.011,.043),'Neck':(.045,.043,0,.019),
                       'Head':(.155,.136,.005,.091)}[n]
            at=head+sy*dy+sz*dz
            oval(at,sx*u,sy*v,52)
            gem(at-sy*v,sx*min(u*.20,.023),sz*min(v*.105,.019))
            if n=='Head':
                # A high arc clears the face in front and both profiles.
                points.clear();lines.clear()
                center=head+sz*.127
                trace([center+sx*(.182*cos(t*pi/32))+sz*(.174*sin(t*pi/32)) for t in range(33)])
                trace([center+sy*(.172*cos(t*pi/32))+sz*(.174*sin(t*pi/32)) for t in range(33)])
                for d in (sx,-sx,sy,-sy):trace([center+d*(.182 if d.x else .172),center+d*(.192 if d.x else .182)-sz*.023])
            width=1.9 if n=='Hips' else 1.45
        elif n.startswith('Shoulder'):
            trace([head+body*.27+sz*.003,head+body*.6+sz*.046,tip+sz*.046,head+body*.75+sz*.013], True)
        elif n.startswith(('Upper arm','Forearm','Thigh','Shin','Hand')):
            radius={'Upper arm':.041,'Forearm':.031,'Thigh':.074,'Shin':.052,'Hand':.026}[n[:-2]]
            brace(radius)
        elif n.startswith(('Knee','Elbow')):
            linejoint(.034 if n.startswith('Knee') else .026)
        elif n.startswith('Arm IK'):
            for plane in ((sx,sy),(sx,sz),(sy,sz)):oval(head,plane[0]*.037,plane[1]*.037,20)
            width=2.1
        elif n.startswith('Leg IK'):
            u=V((cos(YAW[lab]),sin(YAW[lab]),0));v=V((sin(YAW[lab]),-cos(YAW[lab]),0))
            anchor=sole(lab,0,2542)
            trace([anchor+v*f+u*g for f,g in ((-.055,-.026),(-.045,-.046),(.112,-.047),(.139,0),(.112,.047),(-.045,.046),(-.055,.026))],True)
            for k in (-1,1): trace([anchor+v*.026+u*k*.046,anchor+u*k*.049+sz*.102,anchor-v*.025+u*k*.046])
            width=2.1
        elif n.startswith('Foot'):
            oval(head+body*.49,x*.044,z*.046,24)
            trace([head+x*.043+body*.2,head+x*.043+body*.75])
            trace([head-x*.043+body*.2,head-x*.043+body*.75])
        elif n.startswith('Toes'):
            pos=sole(lab,176,2480)
            trace([pos+x*.036-y*.017,pos+y*.031,pos-x*.036-y*.017,pos-y*.005],True)
        else:
            # Deliberately slim for the gaps between articulated fingers.
            r=min(.0047,b.length*.19)
            gem(head+body*.48,y*b.length*.4,z*r)
            gem(head+body*.48,y*b.length*.4,x*r)
            width=1.35
        name='SC Control | '+n
        data=bpy.data.meshes.new(name)
        data.from_pydata(points,lines,[]);data.update()
        widget=bpy.data.objects.new(name,data)
        folder.objects.link(widget)
        widget.hide_render=True
        widget.hide_select=True
        bone.custom_shape=widget
        bone.use_custom_shape_bone_size=False
        bone.custom_shape_wire_width=width
        b.color.palette='CUSTOM'
        b.color.custom.normal=hues[lab or 'mid']
        b.color.custom.select=(.66,1.,.42)
        b.color.custom.active=(1.,.97,.88)
    rig.data.collections.active=rig.data.collections['Body']
    rig.data.bones.active=rig.data.bones['Hips']


def match(rig, family, lab, to_ik):
    """Match one limb's current deform pose and switch. No keys are written.

    Args: armature, 'Arm' or 'Leg', '.L' or '.R', True for IK or False for FK.
    Call on a free pose or insert keys immediately using the returned channels.
    An unreachable IK target matches the limb's current reach, not that target.
    """
    import bpy
    from math import atan2, degrees
    if family not in ('Arm','Leg') or lab not in ('.L','.R'):
        raise ValueError('Choose an Arm or Leg and the side .L or .R')
    if bpy.context.mode not in ('OBJECT','POSE'):
        raise ValueError('Leave Edit Mode before matching a limb')
    if rig.data.pose_position!='POSE':raise ValueError('Enable Pose Position first')
    arms=family=='Arm'
    anatomy=('upper_arm','forearm','hand') if arms else ('thigh','shin','foot')
    fk=('Upper arm','Forearm','Hand') if arms else ('Thigh','Shin','Foot')
    pole=('Elbow' if arms else 'Knee')+lab
    target=family+' IK'+lab
    mix='IK '+family+lab
    pose=rig.pose.bones
    def sync():
        rig.update_tag(refresh={'OBJECT'})
        bpy.context.view_layer.update()
    def align(pb,mat,location=False):
        # Solve channels explicitly, keeping pose scale at one. Euler
        # compatibility keeps earlier keys on the same rotational branch.
        basis=rig.convert_space(pose_bone=pb,matrix=mat,from_space='POSE',to_space='LOCAL')
        if location:pb.location=basis.translation
        rot=basis.to_quaternion()
        if pb.rotation_mode=='QUATERNION':
            rot.make_compatible(pb.rotation_quaternion)
            pb.rotation_quaternion=rot
        elif pb.rotation_mode=='AXIS_ANGLE':
            pb.rotation_axis_angle=(rot.angle,*rot.axis)
        else:
            pb.rotation_euler=rot.to_euler(pb.rotation_mode,pb.rotation_euler)
    sync()
    deform=[pose['DEF-'+n+lab] for n in anatomy]
    if not arms:deform.append(pose['DEF-toe'+lab])
    wanted=[p.matrix.copy() for p in deform]
    ends=[p.tail.copy() for p in deform]
    changed=[];props=[mix]
    if to_ik:
        # Recover the controller transform, including any raised heel offset.
        goal=pose['MCH-goal-'+family+lab]
        control=pose[target]
        desired=wanted[2]@goal.matrix.inverted()@control.matrix
        align(control,desired,True)
        a,b,c=[m.translation for m in wanted[:3]]
        chord=c-a
        if chord.length<1.e-6:raise ValueError('Move the endpoint away from the shoulder or hip')
        chord.normalize()
        offset=(b-a)-chord*(b-a).dot(chord)
        if offset.length<1.e-5:
            offset=-wanted[0].to_3x3().col[2]
            offset-=chord*offset.dot(chord)
        pole_matrix=pose[pole].matrix.copy()
        pole_matrix.translation=b+offset.normalized()*(.30 if arms else .43)
        align(pose[pole],pole_matrix,True)
        changed.extend([target,pole])
        sync()
        # A pole fixes the bend plane but not independent axial twists.
        # The two roll layers preserve those rotations without moving joints.
        labels=('Arm','Forearm') if arms else ('Thigh','Shin')
        for i in (0,1):
            prop=labels[i]+' roll'+lab
            source=pose['MCH-ik-'+anatomy[i]+lab].matrix
            local=(source.inverted()@wanted[i]).to_3x3()
            twist=degrees(atan2(local[0][2]-local[2][0],local[0][0]+local[2][2]))
            rig[prop]=0. if abs(twist)<.0005 else twist
            props.append(prop)
    else:
        for i,n in enumerate(fk):
            align(pose[n+lab],wanted[i])
            changed.append(n+lab)
            sync()
    rig[mix]=1. if to_ik else 0.
    sync()
    if not arms:
        align(pose['Toes'+lab],wanted[3])
        changed.append('Toes'+lab)
        sync()
    error=max(max((dst.head-src.translation).length,(dst.tail-end).length)
              for dst,src,end in zip(deform,wanted,ends))
    return {'bones':changed,'properties':props,'error_mm':error*1000.}
''')

sc_dynamics=_module("sc_dynamics", r'''
"""Position based secondary motion for the Star Cat FK rig (derived from White Dragon Studio 2.6).

One particle per segment end. Poses are sampled without simulation keys.
A fixed-step damped spring follows the animated target. Length, attachments,
angular stops, cross-links and collision are projected before recovering
rotations in each joint's own local space. All coordinates are in meters.
"""
from mathutils import Vector as V,Quaternion as Q
from math import atan2,pi,sin,cos,ceil
import numpy as np
FAMILIES=('Hair','Cloth','Ears','Tail','Jewelry')
SETTINGS={'Motion | '+k:(1.,0.,1.,'这一组的物理叠加强度。设为 0 可保留手调 FK 姿势。修改后重新烘焙。') for k in FAMILIES}
SETTINGS.update({
'Wind X':(0.,-14.,14.,'沿骨架物体局部 X 轴的风力加速度（米/秒²）。正值朝静置角色的左侧。'),
'Wind Y':(0.,-14.,14.,'沿骨架物体局部 Y 轴的风力加速度（米/秒²）。正值朝静置角色的背后。'),
'Wind Z':(0.,-10.,10.,'沿骨架物体局部 Z 轴的风力加速度（米/秒²）。正值为上升气流。'),
'Gust':(0.,0.,12.,'随时间和位置变化的阵风强度（米/秒²）。'),
'Spring':(1.,.5,2.,'回弹频率的倍率。越大越紧跟手调姿势。'),
'Drag':(1.,.35,2.,'提高阻尼可以减弱往复弹动。'),
'Gravity':(1.,0.,2.,'相对于静置造型的重力矩倍率。'),
'Contact':(1.,0.,1.,'身体近似碰撞体、相邻表面和地面的接触响应强度。'),
'Floor level':(0.,-10.,10.,'以骨架物体为基准，沿其局部 Z 轴量取的地面高度（米）。'),
})
PARAMS=tuple(SETTINGS)
def norm(x):return np.sqrt((x*x).sum(axis=-1))
def un(x):return x/np.maximum(norm(x)[...,None],1.e-11)
def dot(a,b):return np.sum(a*b,axis=-1)
def mix(a,b,t):return (1-t)*a+t*b
def _pairs(p,caps):
    # Per-endpoint paired capsule axes. Avoid early radial expansion of trim.
    a,b=caps[:,0,:3],caps[:,1,:3]
    axis=b-a
    u=np.clip(dot(p-a,axis)/np.maximum(dot(axis,axis),1.e-12),0.,1.)
    return p-a-axis*u[:,None],caps[:,0,3]*(1.-u)+caps[:,1,3]*u

class Plan:
    def __init__(self,spec,body,axes,adjust=None):
        names=[];par=[];labels=[];kinds=[];families=[];numbers=[];lines={}
        ordinal=[];parameters={k:[] for k in spec['chains'][0]['params']}
        for curve in spec['chains']:
            indices=[]
            for i,name in enumerate(curve['names']):
                parent=curve['names'][i-1] if i else curve['parent']
                if parent.startswith('SIM-') and parent not in names:raise ValueError('Declare the parent chain first: '+parent)
                par.append(names.index(parent) if parent in names else -1)
                indices.append(len(names));names.append(name)
                labels.append(curve['label']);kinds.append(curve['kind']);families.append(curve['family'])
                numbers.append(i)
                ordinal.append((i+1)/len(curve['names']))
                for k,q in parameters.items():q.append(curve['params'][k][i])
            lines[curve['label']]=np.array(indices,dtype=int)
        self.N=len(names);self.names=names;self.lines=lines
        self.index={n:i for i,n in enumerate(names)}
        self.parents=par;self.labels=labels;self.ordinal=np.array(ordinal)
        self.family=np.array(families);self.kind=np.array(kinds);self.seq=np.array(numbers)
        self.gain_index=np.array([FAMILIES.index(k) for k in families])
        self.body=body;self.ancestor=np.array(par)
        self.connected=self.ancestor>=0
        self.cross=np.array([(self.index[a],self.index[b]) for a,b,k in spec['stitches']],int).reshape((-1,2))
        self.stiff=np.array([k for a,b,k in spec['stitches']])
        self.hascloth=any(self.kind=='skirt')
        self.strips=np.array([lines[key] for key in sorted(lines) if self.kind[lines[key][0]]=='skirt'],int)
        self.fkaxis=axes
        self.rest=axes[:,:3,0]
        self.rest_end=axes[:,:3,1]
        self.up=axes[:,2,2:5].copy()
        self.F=np.array(parameters['frequency'])
        self.damp=np.array(parameters['damping'])
        self.inertia=np.array(parameters['inertia'])[:,None]
        self.gravity=np.array(parameters['gravity'])[:,None]
        self.wind=np.array(parameters['wind'])[:,None]
        self.angle=np.radians(parameters['limit'])
        self.rad=np.array(parameters['radius'])
        self.grnd=np.minimum(np.maximum(self.rad,.002)+.0008,self.rest_end[:,2]-.00001)
        self.base_dirs=self.rest_end-self.rest
        self.base_len=norm(self.base_dirs)
        self.phase=self.rest_end@np.array([2.31,1.43,-2.54])+np.arange(self.N)*.057
        self.params=parameters
        self._contacts(adjust or {})
        self._comb()
        self.mix=np.ones(self.N)
    def _comb(self):
        # Inner locks are fitted around the first 30 cm of the tail. That
        # wide socket shares its datum with the pelvis and lies between
        # particles. Sample its sides and dorsal surface in that local frame.
        rows=[]
        for i,(label,pt) in enumerate(zip(self.labels,self.rest_end)):
            style=label.split('.')[0]
            if style not in ('Aurora','Estuary','Willow','Aeolian','Equinox'):continue
            z=pt[2]
            if z>1.294:continue
            w=np.clip((1.263-z)/.375,0.,1.)
            central=style in ('Aurora','Estuary')
            side=0. if central else (-1. if label.endswith('.R') else 1.)
            rows.append((i,side,1. if central else .24,w*w*(3.-2.*w)))
        c=np.array(rows).reshape((-1,4))
        self.held=c[:,0].astype(int)
        self.side=c[:,1]
        self.back=c[:,2]
        self.place=c[:,3]
    def fit_comb(self,x,origin,strength):
        ids=self.held
        if not len(ids) or strength<1.e-7:return
        R=origin[:3,:3]
        local=(x[ids]-origin[:3,3])@R
        d=local-self.rest_end[ids]
        w=self.place
        # Leave a small amount of ease. A lower lock needs more room
        # immediately behind the dorsal ridge as it slides downward.
        slip=np.maximum(-d[:,2],0.)
        ease=.0045+(1.-w)*.021
        sx=np.maximum(0.,-d[:,0]*self.side-ease+.18*slip)
        sy=np.maximum(0.,-d[:,1]-ease+.68*slip)
        v=np.column_stack((self.side*sx,sy*self.back,np.zeros_like(sx)))
        x[ids]+=(v@R.T)*(strength*w)[:,None]
    def _contacts(self,adjust):
        A,B,kind=self.body['restcaps'],self.rest_end,self.kind
        cs=self.body['caps']
        particle=[];target=[]
        # Proximity is sampled on joint centers and progressively thinned
        # towards the tips. Contacts that already exist at bind are retained.
        for i in range(self.N):
            for j,cap in enumerate(cs):
                zone=cap[0]
                if kind[i] in ('fringe','cheek','crest') and zone!='head':continue
                if self.family[i]=='Ears':continue
                if self.family[i]=='Tail' and zone not in ('pelvis','thigh','calf','foot','hand','forearm'):continue
                if self.family[i]=='Hair' and zone in ('calf','foot'):continue
                if self.family[i]=='Cloth' and kind[i]=='skirt' and zone in ('head','neck','back'):continue
                if self.family[i]=='Cloth' and kind[i]=='sleeve' and zone in ('head','neck'):continue
                if self.family[i]=='Jewelry' and zone in ('back','neck','thigh'):continue
                if np.linalg.norm((A[j,0,:3]+A[j,1,:3])*.5-B[i])>1.12:continue
                particle.append(i);target.append(j)
        a=self.I=np.array(particle,dtype=int);b=self.J=np.array(target,dtype=int)
        offset,r=_pairs(B[a],A[b])
        self.margin=np.minimum(0.,norm(offset)-r-self.rad[a]-.00015)
        
        # Soft barriers at shared volumes: sleeves alongside the dress,
        # hair behind the sleeve flares and tail under the trailing hair.
        # Local coupling on a single panel is carried by the sewn edges.
        connections=[]
        for i in range(self.N):
            if self.family[i]=='Hair' and self.kind[i] in ('outer','back','nape'):
                peers=np.where(np.isin(kind,('tail','sleeve')))[0]
                stretch=0.35;weight=.81
            elif kind[i]=='sleeve':
                peers=np.where((kind=='skirt') & (self.seq<=5))[0]
                stretch=.42;weight=.86
            elif kind[i]=='tail':
                peers=np.where((kind=='skirt')&(self.seq>=1))[0]
                stretch=.42;weight=.96
            else:continue
            for j in peers:
                d=np.linalg.norm(B[i]-B[j])
                if d>stretch:continue
                gap=min(d-.0002,self.rad[i]+self.rad[j]+(.028 if kind[i]=='sleeve' else .006))
                if gap>.003:connections.append((i,j,gap,weight))
        self.barrier=np.array(connections,dtype=float).reshape((-1,4))
        self.P,self.Q=self.barrier[:,:2].astype(int).T
    def solve_contact(self,x,caps,factor,floor=0.):
        if factor<1.e-6:return
        which=self.I
        off,r=_pairs(x[which],caps[self.J])
        dist=norm(off)
        depth=r+self.rad[which]+self.margin-dist
        yes=depth>1.e-7
        if np.any(yes):
            step=off[yes]*(np.minimum(depth[yes],.046)/np.maximum(dist[yes],1.e-8))[:,None]
            k=which[yes]
            count=np.bincount(k,minlength=self.N)
            np.add.at(x,k,step*(factor/np.maximum(1.,count[k]*.74))[:,None])
        p,q=self.P,self.Q
        d=x[p]-x[q]
        reach=norm(d)
        overlap=self.barrier[:,2]-reach
        yes=overlap>0
        if np.any(yes):
            distance=np.maximum(reach[yes],1.e-8)
            push=d[yes]*(np.minimum(overlap[yes],.022)/distance*factor)[:,None]
            frac=self.barrier[yes,3,None]
            np.add.at(x,p[yes],push*frac)
            np.add.at(x,q[yes],push*(frac-1))
        x[:,2]+=np.maximum(0.,floor+self.grnd-x[:,2])*factor
    def links(self,x,rest_lengths):
        a,b=self.cross.T
        d=x[b]-x[a]
        actual=norm(d)
        correction=d*((1.-rest_lengths/np.maximum(actual,1.e-7))*.5*self.stiff)[:,None]
        np.add.at(x,a,correction);np.add.at(x,b,-correction)

def _limit(turn,stop):
    if turn.w>=cos(.5*stop):return turn
    length=(turn.x*turn.x+turn.y*turn.y+turn.z*turn.z)**.5
    if length<1.e-10:return Q()
    g=sin(stop*.5)/length
    return Q((cos(stop*.5),turn.x*g,turn.y*g,turn.z*g))

def _between(a,b):
    # Inputs are directions, producing a signed shortest-arc swing.
    s=a.dot(b);c=a.cross(b)
    if s<-.999999:return a.rotation_difference(b)
    return Q((1.+s,c.x,c.y,c.z)).normalized()

def _project(plan,tips,anchors,bend,rotations=None,gains=None):
    # Traverse along each strand. An attachment may lie along the previous
    # bone, behind its head or at its end. Keep that offset in material space.
    # q stores the world-space difference with respect to this frame's FK.
    actual=[];q=[]
    for i,parent in enumerate(plan.parents):
        if parent<0:
            pivot=anchors[i]
            default=bend[i]
        else:
            pivot=actual[parent]+q[parent]@(anchors[i]-anchors[parent])
            default=q[parent]@bend[i]
        r=V(tips[i])-pivot
        unit=default.normalized()
        swing=_limit(_between(unit,r.normalized()),plan.angle[i]) if r.length_squared>1.e-12 else Q()
        if gains is not None and gains[i]<.999999:swing=Q().slerp(swing,float(gains[i]))
        actual.append(pivot)
        posed=swing@default
        tips[i]=pivot+posed
        if rotations is not None:
            # Bring the world swing into the incoming articulated joint basis.
            base=rotations[i] if parent<0 else q[parent]@rotations[i]
            quat=base.conjugated()@swing@base
            if quat.w<0:quat.negate()
            rotations[i]=quat.normalized()
        q.append(swing if parent<0 else swing@q[parent])
    return tips

class Solver:
    def __init__(self,plan,rate,steps=90,iterations=3):
        self.plan=plan;self.rate=float(rate)
        self.sub=max(1,int(ceil((float(steps)-.0001)/self.rate)))
        self.dt=1./(self.rate*self.sub)
        self.iters=int(iterations);self.vel=None
        self.last=None
        self.stats={'fixed_steps':self.sub,'hz':self.rate*self.sub,'constraints':self.iters,
                'segments':plan.N,'links':len(plan.cross),'capsules':len(plan.body['caps']),
                'contact_pairs':len(plan.I),'strand_pairs':len(plan.P)}
    def play(self,t,axes,targets,caps,params,base_quats,initial=False,origin=None,per_joint=None):
        p=self.plan;h=self.dt
        starts=axes[:,:3,0];ends=axes[:,:3,1]
        gravity=np.einsum('ijk,ik->ij',axes[:,:,2:5],p.up)
        gravity[:,2]-=1.
        if origin is None:origin=np.eye(4)
        current=(starts,ends,targets,caps,params,gravity,origin)
        if self.last is None or initial:
            self.last=tuple(v.copy() for v in current)
            self.x=targets.copy()
            self.vel=np.zeros_like(targets)
        if np.linalg.norm(starts[0]-self.last[0][0])>.55:
            # Prevent a teleported pose from feeding kilometers of acceleration
            # into the next sample. An ordinary cut is reset by the caller.
            self.last=tuple(v.copy() for v in current)
            self.x=targets.copy();self.vel.fill(0.)
        last_goal=self.last[2]
        for step in range(1,self.sub+1):
            at=step/self.sub
            head,tail,goal,coll,settings,g,hip=mix_all(self.last,current,at)
            anchors=list(map(V,head));bend=list(map(V,tail-head))
            # Stable implicit integration of the spring and its air damping.
            wind=settings[5:8];gust=settings[8];gain=settings[9];drag=settings[10]
            fall=settings[11];contact=settings[12]
            omega=2.*pi*gain*p.F
            damping=2.*p.damp*drag*omega
            stiffness=omega*omega
            accel=g*(9.81*fall*p.gravity)
            accel+=p.wind*wind
            if abs(gust)>.00001:
                clock=t-(self.sub-step)*h
                phase=p.phase
                gusts=np.column_stack((np.sin(clock*4.16+phase)+.31*np.sin(clock*8.6-phase*.6),
                    .63*np.sin(clock*3.1-.75*phase),.28*np.cos(5.6*clock-phase)))
                accel+=p.wind*gusts*gust
            delta=goal-last_goal
            prev=self.x
            adv=prev+delta*(1.-p.inertia)
            vel=(self.vel+h*(stiffness[:,None]*(goal-adv)+accel))/(1.+h*damping+h*h*stiffness)[:,None]
            candidate=adv+h*vel
            a,b=p.cross.T
            wanted=norm(tail[b]-tail[a])
            for it in range(self.iters):
                p.links(candidate,wanted)
                p.solve_contact(candidate,coll,contact,settings[13])
                p.fit_comb(candidate,hip,contact)
                _project(p,candidate,anchors,bend)
            self.vel=(candidate-adv)/h
            speed=norm(self.vel)
            self.vel*=np.minimum(1.,5.6/np.maximum(speed,1.e-7))[:,None]
            self.vel[candidate[:,2]<settings[13]+p.grnd+.0005,:2]*=.82
            self.x=candidate;last_goal=goal
        self.last=tuple(v.copy() for v in current)
        # Recover actual local keys only at delivery rate. Scale the final
        # swing per family, so a zero blend restores manual FK exactly.
        local=list(base_quats)
        final=self.x.copy()
        gains=settings[p.gain_index]*(p.mix if per_joint is None else per_joint)
        if gains.min()>=.999999:
            _project(p,final,anchors,bend,local)
        else:
            _project(p,final,anchors,bend,local,gains)
        return np.asarray([q[:] for q in local],dtype='f'),final

def mix_all(prev,current,t):
    return current if t==1. else tuple(mix(a,b,t) for a,b in zip(prev,current))

def support(plan,axes,origin,legs,params=None):
    # Targets are spring equilibria in world space. Preserve the head volume,
    # damp the lower fan toward its pelvis frame on large yaw, and lift the
    # front of a skirt on the thigh side that is advancing.
    targets=axes[:,:,:,1].copy()
    if params is None:return targets
    contact=np.asarray(params)[:,12:13]
    def hip_world(indices):
        return np.einsum('fij,kj->fki',origin[:,:3,:3],plan.rest_end[indices])+origin[:,None,:3,3]
    ids=plan.held
    if len(ids):
        slot=hip_world(ids)
        w=plan.place[None,:]*contact*.84
        movement=norm(targets[:,ids]-slot)
        extend=np.clip((movement-.01)/.10,0.,1.)*.013
        slot+=extend[:,:,None]*origin[:,None,:3,1]
        targets[:,ids]=mix(targets[:,ids],slot,w[:,:,None])
    ids=np.flatnonzero(np.isin(plan.kind,('skirt','panel','ribbon')))
    if len(ids):
        # Knee direction relative to its fitted rest angle in the hip frame.
        v=legs[:,:,1,:]-legs[:,:,0,:]
        d=np.einsum('fki,fji->fjk',origin[:,:3,:3].transpose(0,2,1),v)
        d=un(d)
        hip=hip_world(ids)
        face=np.clip((-.026-plan.rest_end[ids,1])/.086,0.,1.)
        lateral=np.clip(np.abs(plan.rest_end[ids,0])/.115,0.,1.)
        a=np.clip(plan.rest_end[ids,0]/.060+.5,0.,1.)
        rise=np.maximum(-d[:,:,1]-.0905,0.)
        span=np.maximum(-d[:,:,1]-.19,0.)
        lift=rise[:,:1]*a[None,:]+rise[:,1:2]*(1-a[None,:])
        lift*=np.clip(face+.16*lateral,0.,1.)[None,:]*contact
        advance=np.clip(.04+plan.ordinal[ids]*.11,0.,.16)
        lift=lift*advance[None,:]*.10
        targets[:,ids]-=lift[:,:,None]*origin[:,None,:3,1]
        targets[:,ids]+=(.53*lift)[:,:,None]*origin[:,None,:3,2]
    return targets
''')

sc_bake=_module("sc_bake", r'''
"""Build or replace Star Cat secondary animation without overwriting FK keys.

This module uses only Blender's bundled Python. All evaluated transforms are
read from a light, temporary scene containing the armature and rig inputs.
The published layers are ordinary, editable quaternion actions on NLA tracks.
"""
import bpy,time,math,json
from contextlib import contextmanager
from mathutils import Vector as V,Quaternion as Q,Matrix as M
import numpy as np
dyn=sc_dynamics

def manifest(rig):
    # A real ID link survives collection append, including automatic renames.
    source=rig.data.get('SC Dynamics')
    if not isinstance(source,bpy.types.Text):
        source=bpy.data.texts.get(rig.data.get('Studio link layout',''))
    if source is None:
        raise ValueError('找不到角色物理配置，请从母版追加完整的 Star Cat • Actor 集合。')
    return json.loads(source.as_string())

PREFIX='SC | '
OWNER='Star Cat spring simulation v1'
RELEASE='SC • Spring rest'
def init(rig):
    for key,(v,lo,hi,msg) in dyn.SETTINGS.items():
        if key not in rig:rig[key]=v
        rig.id_properties_ui(key).update(min=lo,max=hi,default=v,description=msg)
    return rig
def _motion_catalog(rig):
    """Resolve generated actions by provenance. Labels belong to the animator."""
    ad=rig.animation_data
    found={}
    issues={}
    def parts(strips):
        for part in strips:
            if part.type=='META':
                yield from parts(part.strips)
            elif part.type=='CLIP':
                yield part
    if ad:
        for t in ad.nla_tracks:
            for strip in parts(t.strips):
                a=strip.action
                if not a or a.get('SC origin')!=OWNER:continue
                key=a.get('SC group')
                if not isinstance(key,str) or key not in (*dyn.FAMILIES,RELEASE):
                    issues['?']='Unidentified Star Cat strip. Check its action in the NLA Editor.'
                    continue
                label=key if key!=RELEASE else 'Spring rest'
                if key in found:
                    issues[key]=label+' has multiple strips. Keep one, and store backups as separate Actions.'
                elif len(t.strips)!=1 or t.strips[0]!=strip:
                    issues[key]=label+' shares a track or meta strip. Give it one dedicated NLA track.'
                elif a.get('SC | template') or a.library or len(a.slots)!=1 or strip.action_slot!=a.slots[0]:
                    issues[key]=label+' needs a local working Action with one assigned slot.'
                found[key]=t
    return {k:t for k,t in found.items() if k not in issues},issues

def layer_issue(rig,groups=None,mode='BAKE'):
    """Return a reason before a transaction can touch the NLA stack."""
    targets=set(groups or dyn.FAMILIES)
    owned,conflicts=_motion_catalog(rig)
    for k,message in conflicts.items():
        if mode!='TOGGLE' or k in targets or k in (RELEASE,'?'):return message
    if mode!='PREVIEW':
        for k,t in owned.items():
            if k in targets and k!=RELEASE and t.lock:
                return k+' 已锁定，请在 NLA 编辑器解锁该轨后再操作。'
            if mode=='BAKE' and k in targets and k!=RELEASE:
                strip=t.strips[0]
                if strip.use_animated_influence or strip.use_animated_time or len(strip.modifiers):
                    return k+' 含单独编辑的条带时间、影响或修改器。请先备份该轨并移除这些覆盖，再重算。'
    if mode in {'BAKE','PREVIEW'} and rig.animation_data:
        if any(t.is_solo for t in rig.animation_data.nla_tracks):
            return 'Turn off NLA Solo to evaluate the full pose.'
    return ''

def require_layers(rig,groups=None,mode='BAKE'):
    issue=layer_issue(rig,groups,mode)
    if issue:raise RuntimeError(issue)

def gettracks(rig):
    return {key:t for key,t in _motion_catalog(rig)[0].items() if key!=RELEASE}

def rest_track(rig):
    return _motion_catalog(rig)[0].get(RELEASE)

def curve_stamp(act):
    """Detect edits to the generated key coordinates or handles without names."""
    import hashlib
    h=hashlib.sha256()
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    pts=fc.keyframe_points
                    ident=(fc.data_path,fc.array_index,fc.extrapolation,len(pts),
                           fc.mute,len(fc.modifiers),len(fc.sampled_points))
                    h.update(repr(ident).encode('utf8'))
                    if not pts:continue
                    co=np.empty(2*len(pts),np.float32)
                    for attr in ('co','handle_left','handle_right'):
                        pts.foreach_get(attr,co)
                        h.update(co)
                    style=np.empty(len(pts),np.int32)
                    pts.foreach_get('interpolation',style)
                    h.update(style)
    return h.hexdigest()

def keep_edited(action):
    if not action or action.use_fake_user or action.users>1:return False
    if action.get('SC origin')!=OWNER or action.get('SC group')==RELEASE:return False
    return action.get('SC | baked keys')!=curve_stamp(action)

def rig_data(rig,families=None):
    spec=manifest(rig)
    subset=families is not None
    if families is not None:
        spec['chains']=[x for x in spec['chains'] if x['family'] in families]
        names=set(n for line in spec['chains'] for n in line['names'])
        spec['stitches']=[(a,b,k) for a,b,k in spec['stitches'] if a in names and b in names]
    if subset:
        for x in spec['chains']:
            if x['parent'] not in names:x['parent']='fixed parent'
    if not spec['chains']:raise RuntimeError('No Star Cat secondary joint setup found.')
    d=rig.data.bones
    names=[n for line in spec['chains'] for n in line['names']]
    base=np.empty((len(names),3,5),float)
    for i,name in enumerate(names):
        b=d[name];base[i,:,0]=b.head_local;base[i,:,1]=b.tail_local
        base[i,:,2:]=np.array(b.matrix_local)[:3,:3]
    caps=[]
    def capsule(kind,bone,start,end,r1,r2):
        b=d[bone]
        def pt(t):
            if isinstance(t,(int,float)):return b.head_local.lerp(b.tail_local,t)
            return V(t)
        caps.append((kind,bone,list(pt(start))+[r1],list(pt(end))+[r2]))
    capsule('head','DEF-head',(0,-.012,1.30),(0,.008,1.409),.082,.104)
    capsule('neck','DEF-neck',.02,.96,.032,.028)
    capsule('back','DEF-chest',(0,-.003,1.074),(0,.003,1.206),.064,.055)
    capsule('front','DEF-chest',(0,-.062,1.091),(0,-.047,1.173),.078,.058)
    capsule('pelvis','DEF-pelvis',(0,-.045,.832),(0,-.041,.932),.114,.090)
    capsule('waist','DEF-spine',.0,.95,.079,.076)
    for lab in ('.L','.R'):
        capsule('shoulder','DEF-clavicle'+lab,.05,.95,.040,.043)
        capsule('upperarm','DEF-upper_arm'+lab,.03,1.,.036,.024)
        capsule('forearm','DEF-forearm'+lab,0.,.96,.029,.024)
        capsule('hand','DEF-hand'+lab,.04,1.35,.025,.020)
        capsule('thigh','DEF-thigh'+lab,.033,.98,.078,.043)
        capsule('calf','DEF-shin'+lab,.0,.98,.042,.023)
        capsule('foot','DEF-foot'+lab,0.,.99,.023,.027)
    lut={c[1]:d[c[1]].matrix_local.inverted() for c in caps}
    restcaps=np.array([(c[2],c[3]) for c in caps])
    plan=dyn.Plan(spec,dict(caps=caps,restcaps=restcaps),base)
    plan.inv=lut
    plan.invp=d['DEF-pelvis'].matrix_local.inverted()
    plan.prep=[(lab,lut[lab]@V(a[:3]),lut[lab]@V(b[:3])) for kind,lab,a,b in caps]
    plan.tail=np.where(plan.kind=='tail')[0]
    plan.controls=['FK-'+n[4:] for n in names]
    plan.mix=np.asarray([rig.pose.bones[n].get('Spring mix',1.) for n in plan.controls])
    return plan

def read_pose(plan,rig,tail=None):
    pb=rig.pose.bones
    caps=plan.body['restcaps'].copy()
    for i,(name,a,b) in enumerate(plan.prep):
        pose=pb[name].matrix
        caps[i,0,:3]=pose@a;caps[i,1,:3]=pose@b
    legs=np.array([[pb['DEF-thigh'+s].head[:],pb['DEF-shin'+s].head[:],
                    pb['DEF-foot'+s].head[:],pb['DEF-foot'+s].tail[:]] for s in ('.L','.R')])
    origin=np.array(pb['DEF-pelvis'].matrix@plan.invp,dtype=float)
    axes=np.empty_like(plan.fkaxis)
    quats=[]
    for i,name in enumerate(plan.names):
        bone=pb[name]
        axes[i,:,0]=bone.head[:]
        axes[i,:,1]=bone.tail[:]
        rot=bone.matrix.to_quaternion().normalized()
        axes[i,:,2:]=rot.to_matrix()[:]
        quats.append(rot)
    params=np.array([float(rig.get(k,dyn.SETTINGS[k][0])) for k in dyn.PARAMS])
    # Animated mix is sampled on evaluated FK controls, including custom curves.
    blends=np.clip(np.array([float(pb[name].get('Spring mix',1.)) for name in plan.controls]),0.,1.)
    return axes,caps,origin,legs,params,quats,blends

@contextmanager
def layer_off(rig,scene,plan):
    tracks={k:t for k,t in gettracks(rig).items() if k in plan.family}
    prior={k:track.mute for k,track in tracks.items()}
    pose=rig.pose.bones
    neutral=Q((1,0,0,0))
    old=[pose[n].rotation_quaternion.copy() for n in plan.names]
    try:
        for t in tracks.values():t.mute=True
        for n in plan.names:pose[n].rotation_quaternion=neutral
        yield
    finally:
        for n,rot in zip(plan.names,old):pose[n].rotation_quaternion=rot
        for k,v in prior.items():tracks[k].mute=v

def sample(rig,scene,plan,frames,refresh=True):
    # Reusing the actual armature prevents self-targeting constraints from
    # following the wrong object on a copy. The solve does not evaluate skirts,
    # face geometry, lights or cameras while obtaining its FK reference.
    frame=scene.frame_current;sub=scene.frame_subframe
    helper=bpy.data.scenes.new('SC • pose sample')
    tail=None
    helper.render.fps=scene.render.fps;helper.render.fps_base=scene.render.fps_base
    pose=[]
    try:
        for ob in (rig,):
            if ob is not None:helper.collection.objects.link(ob)
        layer=helper.view_layers[0]
        with layer_off(rig,scene,plan):
            with bpy.context.temp_override(scene=helper,view_layer=layer):
                for f in frames:
                    helper.frame_set(int(f))
                    dg=layer.depsgraph
                    r=rig.evaluated_get(dg)
                    pose.append(read_pose(plan,r,tail.evaluated_get(dg) if tail else None))
    finally:
        bpy.data.scenes.remove(helper)
        if refresh:scene.frame_set(frame,subframe=sub)
    return pose

def simulate(plan,pose,rate,first=1,preroll=12,steps=90,iterations=3,loop=False):
    t=time.perf_counter()
    solver=dyn.Solver(plan,rate,steps=steps,iterations=iterations)
    axes,caps,origin,legs,params,quats,blends=zip(*pose)
    axes=np.asarray(axes);origin=np.asarray(origin);legs=np.asarray(legs)
    targets=dyn.support(plan,axes,origin,legs,params)
    out=[];positions=[]
    frames=len(pose)
    for k in range(-int(preroll),frames):
        j=k%frames if loop else max(0,k)
        at=(first+j-1)/rate if loop else (first+k-1)/rate
        q,tip=solver.play(at,axes[j],targets[j],caps[j],params[j],quats[j],origin=origin[j],per_joint=blends[j])
        if k>=0:out.append(q);positions.append(tip)
    rot=np.array(out);tip=np.array(positions)
    if not np.isfinite(rot).all() or not np.isfinite(tip).all():
        raise RuntimeError('A dynamic joint became invalid. Original tracks have been left untouched.')
    report=solver.stats.copy()
    varying=np.where(np.ptp(blends,axis=0)>1.e-6)[0]
    report['animated_mix']=[plan.controls[i] for i in varying]
    report.update(start=int(first),count=frames,preroll=int(preroll),runtime=round(time.perf_counter()-t,3),groups={})
    for group in dyn.FAMILIES:
        idx=np.where(plan.family==group)[0]
        if not len(idx):continue
        a=np.degrees(2*np.arctan2(dyn.norm(rot[:,idx,1:]),rot[:,idx,0]))
        error=dyn.norm(tip[:,idx]-axes[:,:,:,1][:,idx])*1000.
        report['groups'][group]=dict(segments=len(idx),max_degrees=float(a.max()),max_displacement_mm=float(error.max()),
              median_peak_mm=float(np.median(np.max(error,axis=0))),min_endpoint_z_mm=float(tip[:,idx,2].min()*1000.))
    return rot,tip,report

def _action(rig,plan,rot,group,start):
    a=bpy.data.actions.new(PREFIX+group if group!=RELEASE else RELEASE)
    a['SC origin']=OWNER;a['SC group']=group
    slot=a.slots.new('OBJECT',rig.name)
    layer=a.layers.new('Simulation')
    strip=layer.strips.new(type='KEYFRAME')
    bag=strip.channelbag(slot,ensure=True)
    co=np.empty((rot.shape[0],2),dtype=np.float32)
    co[:,0]=np.arange(start,start+len(rot))
    endpoint=np.array([0,len(rot)-1])
    for i in (range(plan.N) if group==RELEASE else np.where(plan.family==group)[0]):
        name=plan.names[i]
        path=rig.pose.bones[name].path_from_id('rotation_quaternion')
        for j in range(4):
            f=bag.fcurves.new(data_path=path,index=j)
            co[:,1]=rot[:,i,j]
            points=co if np.ptp(co[:,1])>5.e-8 else np.ascontiguousarray(co[endpoint])
            keys=f.keyframe_points
            keys.add(len(points))
            keys.foreach_set('co',points.ravel())
            for key in keys:key.interpolation='LINEAR'
            f.update()
    return a,slot

def create_track(ad,act,slot,start,label,previous=None):
    if act.get('SC origin')==OWNER and act.get('SC group') in dyn.FAMILIES:
        act['SC | baked keys']=curve_stamp(act)
    track=ad.nla_tracks.new(prev=previous) if previous else ad.nla_tracks.new()
    try:
        track.name=label
        strip=track.strips.new(label,int(start),act)
        if hasattr(strip,'action_slot'):strip.action_slot=slot
        strip.blend_type='REPLACE';strip.extrapolation='NOTHING'
        strip.use_auto_blend=False
        strip.blend_in=strip.blend_out=0.
        track.select=False
        return track
    except Exception:
        ad.nla_tracks.remove(track)
        raise

@contextmanager
def silk_pass(rig,plan,rot,start,enabled=True):
    """Supply the first pass to the actual silk sockets for the tassel pass."""
    if not enabled or not plan.hascloth:
        yield
        return
    ad=rig.animation_data_create()
    prev=gettracks(rig).get('Cloth')
    old=prev.mute if prev else False
    a,slot=_action(rig,plan,rot,'Cloth',int(start))
    a['SC origin']=OWNER+' | socket preview'
    track=None
    try:
        if prev:prev.mute=True
        track=create_track(ad,a,slot,start,'SC • Support preview')
        yield
    finally:
        if track:ad.nla_tracks.remove(track)
        if prev:prev.mute=old
        if a.users==0:bpy.data.actions.remove(a)

def solve(rig,scene,start,end,preroll=12,steps=90,iterations=3,groups=None,loop=False):
    requested=set(groups or dyn.FAMILIES)
    plan=rig_data(rig)
    first=int(start);frames=range(first,int(end)+1)
    rate=scene.render.fps/scene.render.fps_base
    ts=time.perf_counter()
    pose=sample(rig,scene,plan,frames,refresh=False)
    tt=time.perf_counter()
    rot,positions,report=simulate(plan,pose,rate,first,preroll,steps,iterations,loop)
    td=time.perf_counter()
    report['sampling']=round(tt-ts,3)
    if 'Jewelry' in requested and 'Jewelry' in plan.family and plan.hascloth:
        # The bail is a dual-quaternion blend of moving skirt joints.
        # The second pass samples the real moving bail under the silk action.
        # This captures its velocity as well as its location. Only secondary
        # jewelry keys are retained. No manual action is used as a scratchpad.
        tiny=rig_data(rig,{'Jewelry'})
        idx=[plan.index[n] for n in tiny.names]
        tiny.phase=plan.phase[idx].copy()
        with silk_pass(rig,plan,rot,first,'Cloth' in requested):
            poses=sample(rig,scene,tiny,frames,refresh=False)
        q,p,r=simulate(tiny,poses,rate,first,preroll,steps,iterations,loop)
        rot[:,idx]=q;positions[:,idx]=p
        report['groups']['Jewelry']=r['groups']['Jewelry']
        report['pendant_seconds']=round(time.perf_counter()-td,3)
    return plan,rot,positions,report

def retire(ad,track):
    """Only release our own replaced actions. User copies and pinned actions survive."""
    act=track.strips[0].action
    if keep_edited(act):
        act.use_fake_user=True
        print('Star Cat kept the edited Action',act.name)
    ad.nla_tracks.remove(track)
    if act and act.users==0 and not act.use_fake_user and act.get('SC origin')==OWNER:
        bpy.data.actions.remove(act)

def create_rest(rig,plan,start):
    """Make native NLA muting neutral, even with no panel or handlers running.
    Blender otherwise retains the last evaluated unkeyed quaternion.
    This track only touches the reserved SIM channels.
    """
    base=np.zeros((2,plan.N,4),np.float32);base[:,:,0]=1.
    action,slot=_action(rig,plan,base,RELEASE,int(start))
    t=create_track(rig.animation_data,action,slot,start,RELEASE)
    t.strips[0].extrapolation='HOLD'
    t.lock=True
    return t

def carry_strip(previous,fresh):
    """Preserve a mixer's mute and edge treatments when replacing its samples."""
    if not previous:return
    old=previous.strips[0];new=fresh.strips[0]
    fresh.mute=previous.mute;new.mute=old.mute
    new.blend_type=old.blend_type
    new.extrapolation=old.extrapolation
    new.use_auto_blend=old.use_auto_blend
    if not old.use_auto_blend:
        a,b=old.blend_in,old.blend_out
        # A shorter replacement still fits both ramps, in the same ratio.
        k=min(1.,(new.frame_end-new.frame_start)/max(a+b,.0001))
        new.blend_in=a*k;new.blend_out=b*k
    if not old.use_animated_influence:new.influence=old.influence
    new.use_reverse=old.use_reverse
def publish(rig,plan,rot,start,groups=None,loop=False):
    if len(rot)<2:raise ValueError('A bake needs at least two frames')
    ad=rig.animation_data_create()
    if ad.use_tweak_mode:raise RuntimeError('Exit NLA Tweak Mode before baking.')
    require_layers(rig,groups)
    replace=gettracks(rig)
    requested=set(groups or dyn.FAMILIES)
    labels={k:(t.name,t.strips[0].name) for k,t in replace.items()}
    added={}
    neutral=None
    if loop:
        # The duplicated sample lies one frame beyond playback, allowing
        # interpolation through the last fractional frame of a cyclic shot.
        rot=np.concatenate((rot,rot[:1]),axis=0)
    try:
        if rest_track(rig) is None:neutral=create_rest(rig,plan,start)
        for family in dyn.FAMILIES:
            if family not in requested or not np.any(plan.family==family):continue
            act,slot=_action(rig,plan,rot,family,int(start))
            act['SC cyclic endpoint']=bool(loop)
            added[family]=create_track(ad,act,slot,start,PREFIX+family,previous=replace.get(family))
            carry_strip(replace.get(family),added[family])
    except Exception:
        for t in added.values():retire(ad,t)
        if neutral is not None:retire(ad,neutral)
        raise
    for k,t in replace.items():
        if k in added:retire(ad,t)
    for k,t in added.items():
        t.name=labels.get(k,(PREFIX+k,None))[0]
        if k in labels:t.strips[0].name=labels[k][1]
    # Existing actions unrelated to our marked tracks remain unchanged.
    return added

def clear(rig,groups=None):
    keys=set(groups or dyn.FAMILIES)
    require_layers(rig,groups,'CLEAR')
    removed=[]
    for k,t in gettracks(rig).items():
        if k in keys:
            retire(rig.animation_data,t);removed.append(k)
    if removed:
        if not gettracks(rig):
            rest=rest_track(rig)
            if rest is not None:retire(rig.animation_data,rest)
        for line in manifest(rig)['chains']:
            if line['family'] in removed:
                for name in line['names']:rig.pose.bones[name].rotation_quaternion=Q()
    return removed

def bake(rig,scene=None,start=None,end=None,preroll=12,steps=90,iterations=3,groups=None,loop=False):
    if scene is None:scene=bpy.context.scene
    start=scene.frame_start if start is None else start;end=scene.frame_end if end is None else end
    if end<=start:raise ValueError('Choose at least two frames.')
    begin=time.perf_counter()
    if rig.animation_data and rig.animation_data.use_tweak_mode:
        raise RuntimeError('Exit NLA Tweak Mode before baking.')
    if rig.animation_data and not rig.animation_data.use_nla:
        raise RuntimeError('Enable NLA playback before baking.')
    if rig.data.pose_position!='POSE':raise RuntimeError('Select Pose Position before baking.')
    require_layers(rig,groups)
    try:
        plan,rot,positions,report=solve(rig,scene,start,end,preroll,steps,iterations,groups,loop)
        tx=time.perf_counter()
        publish(rig,plan,rot,start,groups,loop=loop)
    finally:
        scene.frame_set(scene.frame_current,subframe=scene.frame_subframe)
    report['layering']=round(time.perf_counter()-tx,3)
    report['total']=round(time.perf_counter()-begin,3)
    return report
''')

sc_pose=_module("sc_pose", r'''
"""Poses in the fitted local coordinate system. Body and face remain separate animation inputs."""
import math,bpy
from math import radians,pi,sin,cos
from mathutils import Vector as V,Matrix as M,Quaternion as Q,Euler
RIG,SUFFIX,joint=sc_body.RIG,sc_body.SUFFIX,sc_body.joint
FACE_KEYS=tuple('Blink Smile Open GazeX GazeZ Surprise Shy Happy Angry Worried BlinkL BlinkR JoyEyes BrowUpL BrowUpR BrowDownL BrowDownR BrowSad BrowAnger Blush Pupil Neutral Close Wide Round Frown CornerL CornerR A I U E O'.split())
BODY_KEYS=('IK Arm','IK Leg','Heel lift','Curl','Spread','Thumb','Arm roll','Forearm roll','Thigh roll','Shin roll')
BODY_CONTROLS={'Root','Hips','Spine','Chest','Neck','Head','Look'}
BODY_CONTROLS.update(n+lab for lab in SUFFIX for n in
    ('Shoulder','Upper arm','Forearm','Hand','Thigh','Shin','Foot','Toes','Arm IK','Elbow','Leg IK','Knee'))
BODY_CONTROLS.update(f'{digit} {i}{lab}' for lab in SUFFIX for i in range(1,4)
                     for digit in ('Thumb','Index','Middle','Ring','Little'))
def managed(b):
    # Leave user-added controls and the entire mechanism out of preset operations.
    if b.name in BODY_CONTROLS:return True
    return ('Chain' in b and 'Segment' in b and
            b.name=='FK-'+str(b['Chain'])+'.'+str(b['Segment']).zfill(2))
def left(lab):return 1 if lab=='.L' else -1
def unit(v):return V(v).normalized()
def proj(a,b):return (V(a)-V(b).dot(V(a))*V(b)).normalized()
def basis(y,z):
    y=unit(y);z=proj(z,y)
    return M((y.cross(z),y,z)).transposed().to_quaternion()
def degrees(v):return tuple(radians(a) for a in v)
def local(r,bone,angles,quat=False):
    b=r.pose.bones[bone]
    rest=b.bone.matrix_local.to_quaternion()
    rotation=angles if quat else Euler(degrees(angles),'XYZ').to_quaternion()
    return rest.inverted()@rotation@rest
def world(r,n,angles,quat=False):
    b=r.pose.bones[n];b.rotation_euler=local(r,n,angles,quat).to_euler('XYZ')
def hand_target(r,lab,dirn,thumb):
    # The radial axis runs from the little knuckle to the index knuckle.
    b=r.data.bones
    wrist=b['Hand'+lab].head_local
    first=b['DEF-Index 1'+lab].head_local;last=b['DEF-Little 1'+lab].head_local
    center=(first+last)*.5
    return basis(dirn,thumb)@basis(center-wrist,first-last).inverted()
def wave(r,lab,amount=1.,wave=0.,height=0.,alt=0.):
    sign=left(lab);pb=r.pose.bones
    arm,elbow,hand=['Upper arm'+lab,'Forearm'+lab,'Hand'+lab]
    # Point the elbow away from the hair; keep the hand in the foreground.
    upper=unit((sign*.99,-.356,-.415+height))
    lower=unit((sign*(.14+.186*wave+.091*alt),-.124,.99))
    aim=unit((sign*(.07+wave*.47),-.096,.994))
    radial=unit((-sign,0,.03))
    total=hand_target(r,lab,aim,radial)
    q1=basis(upper,lower)@r.data.bones[arm].matrix_local.to_quaternion().inverted()
    q2=basis(lower,-upper)@r.data.bones[elbow].matrix_local.to_quaternion().inverted()
    for n,q in ((arm,q1),(elbow,q1.inverted()@q2),(hand,q2.inverted()@total)):
        x=local(r,n,q,True)
        if x.w<0:x.negate()
        pb[n].rotation_euler=Q().slerp(x,amount).to_euler('XYZ')
    r['Spread'+lab]=.58*amount;r['Curl'+lab]=.035*amount
    r['Thumb'+lab]=-.06*amount
def offering(r,lab,up,low,palm,roll=0.,pre=0.):
    # In chest space, choose two target directions. Give pronation to the forearm,
    # leaving only the final dorsiflexion to the hand. Start from a neutral wrist.
    sign=left(lab)
    def direct(x):return V((x[0]*sign,*x[1:])).normalized()
    upper,lower,aim=map(direct,(up,low,palm))
    arm,elbow,hand=['Upper arm'+lab,'Forearm'+lab,'Hand'+lab]
    q1=basis(upper,lower)@r.data.bones[arm].matrix_local.to_quaternion().inverted()
    q2=basis(lower,-upper)@r.data.bones[elbow].matrix_local.to_quaternion().inverted()
    aim_thumb=V((-aim.y*sign,aim.x*sign,0)).normalized()
    total=Q(aim,roll*sign)@hand_target(r,lab,aim,aim_thumb)
    joint_local=local(r,elbow,q2.inverted()@total,True)
    frac=joint_local.to_swing_twist('Y')[1]+pre*sign
    # Preserve elbow angle and twist along the fitted forearm axis.
    q3=Q(lower,frac)@q2
    out={}
    for n,q in ((arm,q1),(elbow,q1.inverted()@q3),(hand,q3.inverted()@total)):
        u=local(r,n,q,True)
        if u.w<0:u.negate()
        out[n]=u
    return out

def t_open(r,lab):
    s=left(lab);b=r.data.bones
    prev=Q()
    for link in ('Upper arm','Forearm'):
        name=link+lab
        v=(b[name].tail_local-b[name].head_local).normalized()
        # Retain the projected T line and keep the pole plane defined.
        target=V((s,.013 if link=='Upper arm' else -.011843,0)).normalized()
        q=Q((1,0,0),radians(43 if link=='Upper arm' else 36))@v.rotation_difference(target)
        world(r,name,prev.inverted()@q,True)
        prev=q
    total=hand_target(r,lab,(s,0,0),(0,0,1))
    world(r,'Hand'+lab,prev.inverted()@total,True)
    # A genuine abducted thumb, clear of the index in the calibration view.
    for part,(x,z) in enumerate(((-12.,16.),(-4.,4.),(4.,-2.)),1):
        r.pose.bones['Thumb '+str(part)+lab].rotation_euler=(radians(x),0.,radians(s*z))
    r['Spread'+lab]=.75;r['Curl'+lab]=-.14;r['Thumb'+lab]=-.14
def half_lift(r,lab,spread=.5,lean=23.):
    """Guide the cuff in front of the temple and shoulder waves on the way to a T pose."""
    t_open(r,lab)
    d=left(lab);arc=sin(pi*spread)**.68
    for part in ('Upper arm','Forearm','Hand','Thumb 1','Thumb 2','Thumb 3'):
        n=part+lab;b=r.pose.bones[n]
        q=Q().slerp(b.rotation_euler.to_quaternion(),spread)
        if part=='Upper arm':q=local(r,n,(-lean*arc,-d*4.*arc,-d*8.6*arc))@q
        if part=='Forearm':q=Euler((radians(8.5*arc),0,0)).to_quaternion()@q
        b.rotation_euler=q.to_euler('XYZ')
    r['Spread'+lab]=.75*spread;r['Curl'+lab]=-.14*spread;r['Thumb'+lab]=-.14*spread
def tail_pose(r,turn=0.,lift=0.,flick=0.,dock=0.):
    # Delayed curls are added progressively toward the last third.
    for j in range(1,14):
        amount=.24 if j in (3,4,5) else (.07 if j<10 else .027)
        world(r,'FK-Plume.'+str(j).zfill(2),(lift*(.19 if j in (6,7,8,9,10) else (.009 if j>3 else 0))+(dock if j==3 else 0.),turn*amount+flick*.23*max(0,j-8)/5,0))
def ears(r,a=0.,b=0.,twirl=0.):
    for lab,degrees_ in zip(SUFFIX,(a,b)):
        sign=left(lab)
        world(r,'FK-Ear'+lab+'.01',(-.35*degrees_,sign*degrees_,sign*twirl))
        world(r,'FK-Ear'+lab+'.02',(-.1*degrees_,.24*degrees_*sign,.18*sign*twirl))
def _star_arm(r, lab, angles, digits):
    # Local XYZ channels obtained with sc_body.match. The paired bones mirror Y and Z.
    if lab not in ('.L','.R'):raise ValueError(lab)
    side=1. if lab=='.L' else -1.
    for name,(x,y,z) in zip(('Shoulder','Upper arm','Forearm','Hand'),angles):
        r.pose.bones[name+lab].rotation_euler=(radians(x),radians(side*y),radians(side*z))
    r['IK Arm'+lab]=0.
    r['Curl'+lab],r['Spread'+lab],r['Thumb'+lab]=digits
    r.update_tag()

def cheek_guide(r,lab='.L'):
    """Elbow breakdown for the move from standing to a cheek touch."""
    _star_arm(r,lab,((0.,0.,0.),(46.,1.,44.),(62.,-12.,-32.),(36.,-3.,-4.)),
              (.0175,.085,.105))

def touch_cheek(r,lab='.L'):
    """Raise one hand to the cheek, keeping clearance at the index pad."""
    _star_arm(r,lab,((-.090929,-.038121,.339385),(55.125538,5.433343,25.196315),
                     (105.64972,14.962667,-43.010305),(63.375603,1.754464,-9.60671)),
              (.027954,.36331,.21))
    for digit,angles in [('Middle',(-5.5,7.,3.)),('Ring',(-10.,12.,4.)),('Little',(-15.,19.,8.))]:
        for j,x in enumerate(angles,1):
            r.pose.bones[digit+' '+str(j)+lab].rotation_euler.x=radians(x)
    r.update_tag()

def hands_at_chest(r):
    """Hold both hands before the bodice, clear of the pendant."""
    for lab in ('.L','.R'):
        _star_arm(r,lab,((0.,0.,0.),(36.28024,15.97697,43.43852),
                         (84.06781,-2.75914,-24.85700),(24.14143,-5.65552,1.04622)),
                  (.12,.16,.14))

def layered_arms(r,high='.L'):
    """Stagger both sleeves. The named hand crosses above the other one."""
    low='.R' if high=='.L' else '.L'
    shoulder=(3.79176,2.33362,-7.68090)
    _star_arm(r,high,(shoulder,(62.98292,-1.55533,59.40464),
                      (81.04297,0.,0.),(8.00374,-4.71056,15.12059)),
              (.18,.19,.08))
    _star_arm(r,low,(shoulder,(66.14943,28.95941,77.57060),
                     (61.47925,0.,0.),(10.19230,-11.76243,42.25513)),
              (.18,.19,.08))

def reset(r,face):
    for b in r.pose.bones:
        if managed(b):b.matrix_basis=M.Identity(4)
    for ob,names in ((r,[k+s for s in SUFFIX for k in BODY_KEYS]+['Track eyes']),(face,FACE_KEYS)):
        for name in names:
            if name in ob and isinstance(ob[name],float):
                ui=ob.id_properties_ui(name).as_dict()
                if 'default' in ui:ob[name]=float(ui['default'])
    face.update_tag();r.update_tag()
def pose(r,face,name,express=True):
    reset(r,face)
    pb=r.pose.bones
    def emotion(**keys):
        if express:
            for k,v in keys.items():face[k]=v
    if name=='Relax':pass
    elif name=='HalfLift':
        for l in SUFFIX:half_lift(r,l)
    elif name=='Calibrate':
        for l in SUFFIX:t_open(r,l)
    elif name in ('Wave.L','Wave.R'):
        lab=name[-2:];sign=left(lab);other=SUFFIX[1 if sign>0 else 0]
        wave(r,lab,1.,.65,.09)
        world(r,'Upper arm'+other,(-9,sign*5,0));pb['Forearm'+other].rotation_euler[0]=radians(19)
        world(r,'Head',(-3,-sign*6,-sign*8));world(r,'Chest',(.35,sign*3,sign*6))
        tail_pose(r,3,14,-21);ears(r,-7,6,2)
        pb['Hips'].location=(sign*.009,.003,-.009);r['Curl'+other]=.28
        emotion(Happy=.89,**{'Blink'+('R' if sign>0 else 'L'):.998})
    elif name=='Listen':
        world(r,'Head',(-5,7,16));world(r,'Chest',(1,-4,4));ears(r,7,-13,5)
        for l in SUFFIX:world(r,'Upper arm'+l,(-5,-left(l)*4,0))
        tail_pose(r,-7,14,-10,-1.7)
        pb['Hips'].location=(-.013,.003,-.008)
        emotion(Surprise=.55,GazeX=.27,GazeZ=.28)
    elif name=='Leap':
        pb['Hips'].location=(.012,-.014,-.046)
        pb['Leg IK.L'].location=(.021,-.165,.115)
        world(r,'Leg IK.L',(16.,.8,4.96))
        world(r,'Upper arm.R',(-13,21,0));pb['Forearm.R'].rotation_euler[0]=radians(16)
        world(r,'Upper arm.L',(-18,-14,0));world(r,'Chest',(2,-6,9));world(r,'Head',(-5,4,-16))
        tail_pose(r,11,22,-6);ears(r,4,8)
        emotion(Happy=.74,JoyEyes=.22)
    elif name=='Bow':
        pb['Hips'].location=(0,.041,-.058)
        world(r,'Spine',(7,0,0));world(r,'Chest',(6,0,0));world(r,'Neck',(5,0,0));world(r,'Head',(6,0,-4))
        for l in SUFFIX:world(r,'Upper arm'+l,(-17,-left(l)*7,0))
        tail_pose(r,-6,8,-7);ears(r,10,8)
        emotion(Shy=.66,JoyEyes=1.,Smile=.34)
    elif name=='Turn':
        world(r,'Chest',(0,0,6));world(r,'Upper arm.R',(-11,5,0));world(r,'Head',(-4,1,31));world(r,'Neck',(0,0,5))
        tail_pose(r,-16,9,19,-5.2);ears(r,-4,6)
        emotion(GazeX=.38,GazeZ=.05,Smile=.27)
    elif name=='Back':
        # The back drawing shows a centered tail. Distribute the bend
        # along its natural turns so the tuft does not overrun the opposite leg.
        bends=((0,0),(0,0),(3.6,-13),(8.386,-21.721),(10.953,-4.729),
               (9.306,17.152),(-.619,10.579),(-8.802,1.324),(-10.292,3.782),
               (-10.365,3.854),(-7.791,6.838),(-4.24,9.089),(-3.248,6.719))
        for i,(x,y) in enumerate(bends,1):world(r,f'FK-Plume.{i:02d}',(x,y,0))
    elif name.startswith('CheekGuide.'):
        cheek_guide(r,name[-2:])
        emotion(Shy=.5)
    elif name.startswith('Cheek.'): 
        l=name[-2:];sign=left(l)
        touch_cheek(r,l);ears(r,7*sign,-5*sign,1.6)
        tail_pose(r,-2.7*sign,13,7.2*sign)
        emotion(Shy=.89,Blush=.56,GazeX=-sign*.37,GazeZ=-.075,Close=.46)
    elif name=='AtChest':
        hands_at_chest(r);ears(r,-8.,5.,2.2)
        tail_pose(r,4.,11.5,-14.)
        emotion(Surprise=.24,GazeZ=.16,BrowSad=.63,Open=.27,Blush=.21)
    elif name.startswith('Layered.'):
        l=name[-2:];sign=left(l)
        layered_arms(r,l);ears(r,-6.,11.,-2.25)
        tail_pose(r,-6.,11.,9.*sign)
        emotion(Angry=.79,CornerR=-.18,Close=.33,GazeX=-.21*sign)
    elif name.startswith('Star.'):
        l=name[-2:];sign=left(l)
        target=offering(r,l,(.48,-.42,-.83),(.73,-.71,.74),(.58,-.76,.46),radians(32.),radians(9.))
        for n,q in target.items():pb[n].rotation_euler=q.to_euler('XYZ')
        r['Spread'+l]=.42;r['Curl'+l]=.04;r['Thumb'+l]=-.09
        other='.R' if l=='.L' else '.L'
        world(r,'Upper arm'+other,(-6.1,sign*7.7,0.))
        world(r,'Chest',(-1.86,-2.6*sign,3.7*sign));world(r,'Head',(3.8,1.1*sign,19.*sign))
        tail_pose(r,-3.,13.,-4.);ears(r,-6.*sign,4.*sign,1.3)
        emotion(Surprise=.24,Smile=.27,GazeX=sign*.5,GazeZ=-.24,BrowUpR=.27)
    elif name=='Paw':
        wave(r,'.L',1.,-.73,-.12,.95);wave(r,'.R',1.,-.7,-.063,.92)
        r['Curl.L']=.79;r['Curl.R']=.7
        world(r,'Head',(-7,7,6));world(r,'Chest',(2,-4,-4))
        pb['Hips'].location=(0,.016,-.042)
        tail_pose(r,5,17,13);ears(r,11,-6)
        emotion(Happy=.73,A=.25)
    else:raise ValueError(name)
    face.update_tag();r.update_tag();bpy.context.view_layer.update()
POSES={'Relax':'原画站姿','HalfLift':'平举 · 过渡','Calibrate':'平举 · 校准','Listen':'听见星声','Wave.L':'左手招呼','Wave.R':'右手招呼','Paw':'猫爪','Leap':'轻步','Bow':'行礼','Turn':'回望','Back':'背面尾姿'}
POSES.update({'CheekGuide.L':'左手触颊 · 过渡','CheekGuide.R':'右手触颊 · 过渡','Cheek.L':'左手触颊','Cheek.R':'右手触颊','AtChest':'许愿',
              'Layered.L':'抱臂 · 左在上','Layered.R':'抱臂 · 右在上','Star.L':'左掌接星','Star.R':'右掌接星'})
''')

TAB='星辉'
MOODS={'Neutral':'中性','Surprise':'惊讶','Shy':'害羞','Happy':'开心','Angry':'生气','Worried':'担忧'}
EYES={'Blink':'眨眼','BlinkL':'眨左眼','BlinkR':'眨右眼','JoyEyes':'笑眼','Pupil':'瞳孔',
      'BrowUpL':'左眉抬起','BrowUpR':'右眉抬起','BrowDownL':'左眉压低','BrowDownR':'右眉压低','BrowAnger':'蹙眉','BrowSad':'忧眉','Blush':'脸红'}
MOUTH={'Open':'张口','Close':'闭唇','Smile':'微笑','Frown':'抿嘴','Wide':'横向拉开','Round':'圆唇','CornerL':'左嘴角','CornerR':'右嘴角'}
VOWELS={v:v for v in 'AIUEO'}
LIP_KEYS=(*VOWELS,*MOUTH)
GROUPS={'Hair':'头发','Cloth':'布料','Ears':'猫耳','Tail':'猫尾','Jewelry':'垂饰'}
FX={'Wind X':'横风 X','Wind Y':'前后风 Y','Wind Z':'升降风 Z','Gust':'阵风','Spring':'回弹速度','Drag':'阻尼','Gravity':'重力','Contact':'碰撞响应','Floor level':'地面高度'}
LIGHT={'Azimuth':'光线方位','Elevation':'光线仰角','Paint':'图集权重','Shading':'明暗层次','Jaw':'颌下阴影','Profile':'眼鼻唇线柔化','Silk':'发丝高光','Rim':'边缘光','Crystals':'星晶闪光'}
LIMBS={'Arm':'手臂','Leg':'腿'}
COLS={'Body':'躯干','Eyes & ears':'眼与耳','Arms FK':'手臂 FK','Arms IK':'手臂 IK','Legs FK':'腿部 FK','Legs IK':'腿部 IK','Fingers':'手指'}
COLS.update({'FK • '+k:v for k,v in GROUPS.items()})
CAMERAS={'01 • Full':'全身','02 • Portrait':'面部','03 • Profile':'侧脸','04 • Expression':'斜侧',
         '05 • Hair':'后发','06 • Three-quarter':'斜角全身','07 • T Pose':'平举宽幅','08 • Back':'背面全身','09 • Side':'侧身'}
KEYS=sc_pose.BODY_KEYS
def asset(r,key):
    if not r:return None
    return next((col[key] for col in r.users_collection if key in col),None)
def is_actor(ob):
    return ob and ob.type=='ARMATURE' and ob.get('Star Cat Studio')
def actors(c):
    return [ob for ob in c.scene.objects if is_actor(ob)]
def key_time(scene):
    return scene.frame_current+scene.frame_subframe
def model(c):
    obs=c.scene.objects
    picked=c.object
    r=picked if is_actor(picked) else picked.parent if picked else None
    if not is_actor(r):
        # Empty controls are collection assets, not necessarily rig children.
        choices=actors(c)
        if len(choices)==1:r=choices[0]
        else:
            matches=[a for a in choices if picked and picked in (asset(a,'SC Face'),asset(a,'SC Palette'))]
            if len(matches)!=1:return None,None
            r=matches[0]
    if not r:return None,None
    f=asset(r,'SC Face') or obs.get('Face')
    if not f or obs.get(f.name)!=f or not all(k in f for k in ('Happy','Blink','GazeX')):return r,None
    if f.parent and f.parent!=r:return r,None
    return r,f
def palette(c):
    r,_=model(c)
    if not r:return None
    return asset(r,'SC Palette') or c.scene.objects.get('Light • Palette')
def prop(k):return '["'+k+'"]'
def redraw(c):
    for area in c.screen.areas if c.screen else []:area.tag_redraw()
    c.view_layer.update()
def props(layout,ob,labels):
    for k,n in labels.items():
        if k in ob:layout.prop(ob,prop(k),text=n,slider=True)
def op(layout,cmd,text,**kwargs):
    button=layout.operator('starcat.'+cmd,text=text)
    for k,v in kwargs.items():setattr(button,k,v)
    return button
def keyprop(ob,k,fr):
    if k in ob:ob.keyframe_insert(data_path=prop(k),frame=fr,group='Face' if ob.type=='MESH' else 'Settings')
def keybone(pb,fr):
    if not all(pb.lock_location):pb.keyframe_insert(data_path='location',frame=fr,group=pb.name)
    if not all(pb.lock_rotation):
        path={'QUATERNION':'rotation_quaternion','AXIS_ANGLE':'rotation_axis_angle'}.get(pb.rotation_mode,'rotation_euler')
        pb.keyframe_insert(data_path=path,frame=fr,group=pb.name)
def keyface(f,fr,channels=sc_pose.FACE_KEYS):
    for k in channels:
        if isinstance(f[k],float):keyprop(f,k,fr)
def pose_bones(r,all_chains=False,skip=()):
    for b in r.pose.bones:
        if not sc_pose.managed(b) or b.name in skip:continue
        if not all_chains and b.name.startswith('FK-') and not b.name.startswith(('FK-Plume','FK-Ear')):continue
        yield b
def body_props(skip=()):
    for lab in sc_body.SUFFIX:
        for k in KEYS:yield k+lab
    if 'Look' not in skip:yield 'Track eyes'
    yield from ('Fit skirt','Drape sleeves','Hair release')
def keybody(r,fr,all_chains=False,skip=()):
    for b in pose_bones(r,all_chains,skip):keybone(b,fr)
    for k in body_props(skip):keyprop(r,k,fr)
def neutral(f):
    for k in sc_pose.FACE_KEYS:
        if isinstance(f[k],float):f[k]=float(f.id_properties_ui(k).as_dict().get('default',0))
    f.update_tag()
def show_controls(c,enabled):
    r,f=model(c)
    if not r or not f:raise ValueError('请先选中要操作的星辉角色。')
    if enabled:
        if c.mode not in ('OBJECT','POSE'):raise ValueError('请先退出编辑或绘制模式。')
        if c.mode=='POSE' and c.object!=r:bpy.ops.object.mode_set(mode='OBJECT')
        if not r.visible_get():raise ValueError('请先在大纲视图显示 Star Cat Rig 及其集合。')
        for o in list(c.selected_objects):
            if o!=r:o.select_set(False)
        c.view_layer.objects.active=r;r.select_set(True)
        if c.mode!='POSE':bpy.ops.object.mode_set(mode='POSE')
        r.data.bones.active=r.data.bones['Hips'];r.pose.bones['Hips'].select=True
    elif c.mode=='POSE' and c.object==r:bpy.ops.object.mode_set(mode='OBJECT')
    for area in c.screen.areas if c.screen else ():
        if area.type=='VIEW_3D':area.spaces.active.overlay.show_overlays=enabled
def want_keys(c):
    return c.scene.sc_with_keys or c.scene.tool_settings.use_keyframe_insert_auto
def guard(c):
    if c.mode not in ('POSE','OBJECT'):raise ValueError('请先返回物体模式或姿态模式。')
    r,f=model(c)
    if not r and len(actors(c))>1:raise ValueError('场景内有多个星辉角色。请先选中目标角色的网格或骨架。')
    if not r or not f:raise ValueError('请检查已追加完整的 Star Cat • Actor 集合。')
    for ob in (r,f):
        ad=ob.animation_data
        if ad and ad.use_tweak_mode:raise ValueError('请先退出 NLA 条带编辑。')
def curves(ad):
    if not ad or not ad.action:return
    for layer in ad.action.layers:
        for st in layer.strips:
            for bag in st.channelbags:
                if bag.slot==ad.action_slot:yield from bag.fcurves
def check_strips(ob,paths):
    """Check every intended channel before changing any part of an authored pose."""
    if not ob or not ob.is_editable:raise ValueError('动画目标不可编辑，请先制作本地副本。')
    ad=ob.animation_data
    if not ad:return
    if ad.use_tweak_mode:raise ValueError('请先退出 NLA 条带编辑。')
    if ad.action and not ad.action.is_editable:raise ValueError('活动动作是只读的，请使用本地动作。')
    for fc in curves(ad):
        if fc.data_path not in paths:continue
        group=fc.group
        if fc.lock or (group and group.lock):
            raise ValueError('曲线或组已锁定，未插帧。请检查 '+fc.data_path)
        if fc.mute or (group and group.mute):
            raise ValueError('曲线或组已静音，未插帧。请检查 '+fc.data_path)
        if fc.sampled_points:
            raise ValueError('采样曲线需要先转为普通关键帧。请检查 '+fc.data_path)
    for fc in ad.drivers:
        if fc.data_path in paths and not fc.mute:
            raise ValueError('目标通道已有驱动，未插帧。请检查 '+fc.data_path)
    if not ad.use_nla or not ad.nla_tracks:return
    solo=any(t.is_solo for t in ad.nla_tracks)
    def affected(strips):
        for st in strips:
            if st.mute:continue
            if st.type=='META':
                if affected(st.strips):return True
            elif st.type=='CLIP' and st.action:
                if any(fc.data_path in paths and not fc.mute and not (fc.group and fc.group.mute)
                       for fc in curves(st)):return True
        return False
    for t in ad.nla_tracks:
        if t.mute or (solo and not t.is_solo):continue
        if affected(t.strips):
            raise ValueError('NLA 轨道「'+t.name+'」在控制同一通道。请先在副本中将该片段转为活动动作并静音原轨，再插帧。')
def control_paths(r,bones=None,all_chains=True,skip=()):
    paths=set()
    for b in pose_bones(r,all_chains,skip) if bones is None else bones:
        if not sc_pose.managed(b):continue
        if not all(b.lock_location):paths.add(b.path_from_id('location'))
        if not all(b.lock_rotation):
            paths.add(b.path_from_id({'QUATERNION':'rotation_quaternion','AXIS_ANGLE':'rotation_axis_angle'}.get(b.rotation_mode,'rotation_euler')))
    if bones is None:
        paths.update(prop(k) for k in body_props(skip))
    return paths
def match_paths(r,kind,lab):
    # Source and destination have to be bracketed together. Otherwise a later
    # return to FK can pull the arm backwards through the preceding shot.
    arm=kind=='Arm'
    names=['Upper arm','Forearm','Hand','Arm IK','Elbow'] if arm else ['Thigh','Shin','Foot','Leg IK','Knee','Toes']
    custom=(['IK Arm','Arm roll','Forearm roll'] if arm else ['IK Leg','Thigh roll','Shin roll','Heel lift'])
    paths={}
    for word in names:
        b=r.pose.bones[word+lab]
        if not all(b.lock_location):paths[b.path_from_id('location')]=b.name
        if not all(b.lock_rotation):
            key={'QUATERNION':'rotation_quaternion','AXIS_ANGLE':'rotation_axis_angle'}.get(b.rotation_mode,'rotation_euler')
            paths[b.path_from_id(key)]=b.name
    for name in custom:paths[prop(name+lab)]='Settings'
    return paths

def split_bezier(a,b,frame):
    """Old outgoing handle and new incoming handle at a curve boundary."""
    lo,hi=0.,1.
    p=a.co.copy();q=a.handle_right.copy();u=b.handle_left.copy();v=b.co.copy()
    size=abs(q.x-p.x)+abs(v.x-u.x)
    if size>v.x-p.x:
        k=(v.x-p.x)/size;q=p+(q-p)*k;u=v+(u-v)*k
    for _ in range(28):
        t=(lo+hi)*.5
        x=p.lerp(q,t);y=q.lerp(u,t);z=u.lerp(v,t)
        h=x.lerp(y,t);pt=h.lerp(y.lerp(z,t),t)
        if pt.x<frame:lo=t
        else:hi=t
    return x,h

def capture_boundary(r,paths,frame):
    lookup={(fc.data_path,fc.array_index):fc for fc in curves(r.animation_data)}
    saved={}
    for path in paths:
        values=r.path_resolve(path)
        if isinstance(values,(float,int)):values=(values,)
        for i,v in enumerate(values):
            curve=lookup.get((path,i));value=float(v)
            sides=[];incoming=None;style='CONSTANT'
            if curve:
                if curve.lock or (curve.group and curve.group.lock):
                    raise ValueError('已锁定的动画通道不能自动插入切换键。')
                if curve.modifiers or curve.sampled_points or curve.mute or (curve.group and curve.group.mute):
                    raise ValueError('肢体曲线有修改器、采样点或静音。请在动作副本上烘焙为普通关键帧后再切换。')
            if curve and curve.keyframe_points:
                value=curve.evaluate(frame)
                old=list(curve.keyframe_points)
                left=[q for q in old if q.co.x<=frame+.0001]
                sides=[[q.co.x,q.handle_left.copy(),q.handle_right.copy()] for q in left]
                if left and left[-1].co.x<frame-.0001:
                    if len(left)<len(old) and left[-1].interpolation=='BEZIER':
                        sides[-1][2],incoming=split_bezier(left[-1],old[len(left)],frame)
                        style='BEZIER'
                    elif len(left)==len(old):
                        style=curve.extrapolation
                    else:
                        style=left[-1].interpolation
                        if style not in ('LINEAR','CONSTANT'):
                            raise ValueError('切换区间使用特殊缓动。请在副本中烘焙为普通关键帧或改用贝塞尔、线性、常量。')
            saved[(path,i)]=(value,sides,incoming,style)
    return saved
def restore_boundary(r,saved,frame,mix):
    for fc in curves(r.animation_data):
        item=saved.get((fc.data_path,fc.array_index))
        if not item:continue
        y,prior,incoming,style=item
        exact=next((q for q in fc.keyframe_points if abs(frame-q.co.x)<.0001),None)
        if exact is None:
            exact=fc.keyframe_points.insert(frame,y,options={'FAST'})
            # Continue an earlier hold exactly; a source change can still
            # interpolate over the last frame before the discrete mode switch.
            if fc.data_path!=mix:exact.interpolation='LINEAR'
            if prior and style in ('CONSTANT','LINEAR'):
                last=next(q for q in fc.keyframe_points if abs(q.co.x-prior[-1][0])<.0001)
                last.interpolation=style
        if fc.data_path==mix:exact.interpolation='CONSTANT'
        if incoming is not None:
            # Blender can move a free incoming tangent while recomputing the
            # opposing auto handle on a nearly horizontal segment.
            exact.handle_left_type=exact.handle_right_type='FREE';exact.handle_left=incoming
        fc.update()
        # Auto handles are coupled. Freeing only one at a key earlier
        # than the cut may change its other handle after the next update.
        # Recheck neighbours because Blender smooths across several keys.
        for _ in range(len(prior)+2):
            lookup={q.co.x:q for q in fc.keyframe_points}
            restored=False
            cut=lookup.get(frame) or min(lookup.values(),key=lambda q:abs(q.co.x-frame))
            if incoming is not None and (cut.handle_left-incoming).length>1.e-7:
                cut.handle_left_type=cut.handle_right_type='FREE';cut.handle_left=incoming
                restored=True
            for x,lp,rp in prior:
                q=lookup[x]
                pair=x<frame-.0001
                if (q.handle_left-lp).length>2.e-6 or (pair and (q.handle_right-rp).length>2.e-6):
                    q.handle_left_type='FREE'
                    if pair:q.handle_right_type='FREE'
                    q.handle_left=lp
                    if pair:q.handle_right=rp
                    restored=True
            if not restored:break
            fc.update()

def preserve_later(r,paths,channel,frame):
    """Store the outgoing curve at the next mode key, plus unaffected handles on later keys."""
    active=[fc for fc in curves(r.animation_data) if fc.data_path in paths]
    anchor=next((q for fc in active if fc.data_path==channel for q in fc.keyframe_points if q.co.x>frame+.01),None)
    if anchor is None:return None,{}
    tick=anchor.co.x
    return (tick,anchor.co.y),{(fc.data_path,fc.array_index):[
        (p.co.x,p.handle_left.copy(),p.handle_right.copy()) for p in fc.keyframe_points if p.co.x>=tick-.0001] for fc in active}
def restore_later(r,anchor,stored):
    if not anchor:return
    for fc in curves(r.animation_data):
        later=stored.get((fc.data_path,fc.array_index))
        if not later:continue
        for _ in range(len(later)+1):
            lookup={p.co.x:p for p in fc.keyframe_points}
            changed=False
            for x,lft,rgt in later:
                p=lookup[x]
                both=x>anchor[0]+.0001
                if (p.handle_right-rgt).length>2.e-6 or (both and (p.handle_left-lft).length>2.e-6):
                    # An auto handle can recouple its outgoing tangent
                    # near the re-entry point even if one side is free.
                    arriving=p.handle_left.copy()
                    p.handle_right_type=p.handle_left_type='FREE'
                    p.handle_right=rgt
                    p.handle_left=lft if both else arriving
                    changed=True
            if not changed:break
            fc.update()

def step_key(curve,at,value):
    q=curve.keyframe_points.insert(at,value,options={'FAST'})
    q.interpolation='CONSTANT';q.type='GENERATED'
    curve.update()

def return_guide(r,kind,lab,toik,paths,frame,tick,scene,source_mode=None):
    """Sample the *original* path without moving the current frame or touching unsaved edits."""
    probe=bpy.data.scenes.new('SC • switch sample')
    probe.render.fps=scene.render.fps;probe.render.fps_base=scene.render.fps_base
    data=[]
    try:
        layer=probe.view_layers[0]
        # Blender remaps the copy's self constraints, poles and variable IDs.
        # One fresh instance per sample also isolates unkeyed controls.
        with bpy.context.temp_override(scene=probe,view_layer=layer):
            # Sample a little more densely on long arcs. Later keep only the
            # additional handles that measurably improve the fit.
            count=3
            while tick-frame>count*1.1 and count<24:count*=2
            for i in range(1,count+1):
                fraction=i/count
                node=r.copy()
                try:
                    probe.collection.objects.link(node)
                    # Activate the dependency graph *before* setting time. A
                    # newly built graph can still hold the old, unevaluated
                    # RNA pose on its very first subframe.
                    bpy.context.evaluated_depsgraph_get()
                    at=frame+(tick-frame)*fraction
                    probe.frame_set(int(at//1),subframe=at-at//1)
                    if source_mode is not None:node["IK "+kind+lab]=source_mode
                    landing=sc_body.match(node,kind,lab,toik)
                    point={}
                    for path in paths:
                        v=node.path_resolve(path)
                        for i,n in enumerate((v,) if isinstance(v,(float,int)) else v):
                            point[path,i]=float(n)
                    data.append(point)
                finally:
                    bpy.data.objects.remove(node,do_unlink=True)
    finally:
        bpy.data.scenes.remove(probe)
    return data,landing['error_mm']

def fit_return(fc,start,end,tick,values):
    """Keep authored targets. Subdivide a clean span only where one cubic misses the arc."""
    keys=[q for q in fc.keyframe_points if start-.001<=q.co.x<=end+.001]
    if len(keys)!=2:return
    a,b=keys
    if abs(a.co.x-start)>.001 or abs(b.co.x-end)>.001:return
    y=[a.co.y,*values]
    period=360. if ' roll.' in fc.data_path else (6.28318530718 if fc.data_path.endswith('rotation_euler') else 0.)
    if period:
        # Stay on a single rotational branch, including at the generated step.
        for i in range(1,len(y)):y[i]+=period*round((y[i-1]-y[i])/period)
    allowed=.035 if period==360 else (.000003 if 'Arm IK' in fc.data_path and fc.data_path.endswith('location') else
             .00001 if fc.data_path.endswith('location') else .00024)
    spans=[]
    def fit(i,j):
        n=j-i
        y0,y1,y2,y3=y[i],y[i+n//3],y[j-n//3],y[j]
        h=3*y1-1.5*y2-5*y0/6+y3/3
        k=3*y2-1.5*y1-5*y3/6+y0/3
        if n>3:
            for v in range(i+1,j):
                u=(v-i)/n;w=1-u
                if abs(w**3*y0+3*w*w*u*h+3*w*u*u*k+u**3*y3-y[v])>allowed:
                    m=(i+j)//2;fit(i,m);fit(m,j);return
        spans.append((i,j,h,k))
    fit(0,len(values))
    def when(i):return start+(tick-start)*i/len(values)
    for i,j,h,k in spans[1:]:
        q=fc.keyframe_points.insert(when(i),y[i],options={'FAST'})
        q.type='GENERATED'
    keys=[q for q in fc.keyframe_points if start-.001<=q.co.x<=end+.001]
    for (i,j,h,k),a,b in zip(spans,keys,keys[1:]):
        incoming=a.handle_left.copy()
        a.interpolation='BEZIER'
        a.handle_left_type=a.handle_right_type='FREE'
        b.handle_left_type=b.handle_right_type='FREE'
        b.co.y=y[j]
        a.handle_left=incoming
        a.handle_right=(when(i+(j-i)/3),h)
        b.handle_left=(when(j-(j-i)/3),k)
    fc.update()

def pose_return(r,kind,side,tick,remember=False):
    # Authorize only an untouched generated span on this Action slot.
    import hashlib
    ad=r.animation_data
    if not ad or not ad.action or not ad.action_slot:return
    paths=match_paths(r,kind,side)
    active={(fc.data_path,fc.array_index):fc for fc in curves(ad) if fc.data_path in paths}
    mark='SC join %s %s%s %.6f'%(ad.action_slot.handle,kind,side,tick)
    landing=tick-.015625
    targets=sorted(key for key,fc in active.items() if any(
        p.type=='GENERATED' and abs(p.co.x-landing)<.0001 for p in fc.keyframe_points))
    if not targets and mark not in ad.action:return
    mode=active.get((prop('IK '+kind+side),0))
    prior=[p for p in mode.keyframe_points if p.co.x<tick-.001] if mode else []
    end=next((p.co.y for p in mode.keyframe_points if abs(p.co.x-tick)<.0001),None) if mode else None
    if prior and end is not None and prior[-1].interpolation=='CONSTANT':
        start,origin=tuple(prior[-1].co)
        def stamp(p):
            return (tuple(p.co),p.interpolation,p.handle_left_type,p.handle_right_type,
                    tuple(p.handle_left) if p.handle_left_type=='FREE' else (),
                    tuple(p.handle_right) if p.handle_right_type=='FREE' else ())
        payload=[(key,[stamp(p) for p in active[key].keyframe_points
                      if start+.0001<p.co.x<tick-.0001 and p.type=='GENERATED']) for key in targets]
        modified=any(fc.modifiers or fc.sampled_points for fc in active.values())
        code=hashlib.sha256(repr((start,origin,end,payload)).encode()).hexdigest()[:24]
        if remember:
            ad.action[mark]=code
            return
        if not modified and ad.action.get(mark)==code and start<tick-.26 and origin in (0.,1.) and abs(origin-end)>.00001:
            return kind,side,start,bool(origin),end,targets
    if not remember:
        label=('左' if side=='.L' else '右')+('臂' if kind=='Arm' else '腿')
        raise ValueError('第 %g 帧%s回切键被编辑或来源不明，未改动姿势。请在动作副本中重做该段切换。'%(tick,label))

def refresh_pose_return(r,scene,tick,plan):
    kind,side,start,toik,value,targets=plan
    paths=match_paths(r,kind,side)
    landing=tick-.015625
    guide,_=return_guide(r,kind,side,toik,paths,start,tick,scene,source_mode=value)
    active={(fc.data_path,fc.array_index):fc for fc in curves(r.animation_data) if fc.data_path in paths}
    for key in targets:
        fc=active[key]
        seq=fc.keyframe_points
        for j in range(len(seq)-1,-1,-1):
            p=seq[j]
            if start+.0001<p.co.x<landing-.0001 and p.type=='GENERATED':seq.remove(p,fast=True)
        values=[row[key] for row in guide]
        step_key(fc,landing,values[-1])
        fit_return(fc,start,landing,tick,values)
    pose_return(r,kind,side,tick,True)
    r.update_tag()

def change_limb(r,kind,lab,toik,scene,insert):
    frame=key_time(scene);channel=prop('IK '+kind+lab)
    paths=match_paths(r,kind,lab)
    if insert:check_strips(r,paths)
    endpoints=capture_boundary(r,paths,frame) if insert else {}
    anchor,stored=preserve_later(r,paths,channel,frame) if insert else (None,{})
    # Both sets of controls contribute on a deliberately blended source.
    # Retain its incoming motion right up to the cut instead of pulling the
    # destination to its new coordinates over the last whole frame.
    blended=insert and .00001<endpoints[channel,0][0]<.99999
    cut=frame-(.03125 if blended else 1.)
    has_earlier=any(p[0]<frame-.0001 for v in endpoints.values() for p in v[1])
    saved=capture_boundary(r,paths,cut) if insert and (frame>scene.frame_start or has_earlier) else {}
    guide=None
    if anchor and abs(anchor[1]-float(toik))>1.e-5 and anchor[0]>frame+.26:
        guide,landing_error=return_guide(r,kind,lab,toik,paths,frame,anchor[0],scene)
    result=sc_body.match(r,kind,lab,toik)
    if insert:
        for path,group in paths.items():r.keyframe_insert(data_path=path,frame=frame,group=group)
        active={(fc.data_path,fc.array_index):fc for fc in curves(r.animation_data) if fc.data_path in paths}
        mode=active[channel,0]
        here=next(q for q in mode.keyframe_points if abs(q.co.x-frame)<.001)
        here.interpolation='CONSTANT';mode.update()
        to_paths={prop(k) for k in result['properties']}
        to_paths.update(path for path,group in paths.items() if group in result['bones'])
        if guide:
            t=anchor[0];landing=t-.015625
            fresh=not any(p.type=='GENERATED' and frame<p.co.x<t for fc in active.values() for p in fc.keyframe_points)
            for (path,i),fc in active.items():
                if path not in to_paths or path==channel or paths[path]=='Toes'+lab:continue
                if any(t-.135<q.co.x<t-.01 for q in fc.keyframe_points):continue
                values=[row[path,i] for row in guide]
                step_key(fc,landing,values[-1])
                fit_return(fc,frame,landing,t,values)
            result['until']=t;result['landing_mm']=landing_error
        if saved:
            old={key:value for key,value in endpoints.items() if key[0] not in to_paths}
            guard={key:value for key,value in saved.items() if key[0] in to_paths}
            if blended:
                for key in guard:step_key(active[key],frame-.015625,endpoints[key][0])
            restore_boundary(r,old,frame,channel)
            restore_boundary(r,guard,cut,channel)
        restore_later(r,anchor,stored)
        if guide and fresh:pose_return(r,kind,lab,t,True)
        r.update_tag()
    return result

class STARCAT_OT_controls(Operator):
    bl_idname='starcat.controls';bl_label='显隐控制器';bl_options={'UNDO'}
    enable:BoolProperty()
    def execute(self,c):
        try:show_controls(c,self.enable);redraw(c)
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}

def bone_options(scene,c,edit_text):
    r,_=model(c)
    if not r:return
    needle=edit_text.strip().casefold()
    for b in pose_bones(r,True):
        part=next((COLS[k.name] for k in b.bone.collections if k.name in COLS),'')
        if needle in b.name.casefold() or needle in part.casefold():
            yield b.name,part

class STARCAT_OT_find(Operator):
    bl_idname='starcat.find';bl_label='选中控制骨';bl_options={'UNDO'}
    bl_description='在当前角色上打开对应组并选中一根控制骨。保留动作和镜头'
    def execute(self,c):
        try:
            r,_=model(c)
            if not r:raise ValueError('请先选中要操作的星辉角色。')
            key=c.scene.sc_bone.strip().casefold()
            pb=next((p for p in pose_bones(r,True) if p.name.casefold()==key),None)
            if not pb:raise ValueError('请从列表选择控制骨，或从位置图复制完整名称。')
            group=next((g for g in pb.bone.collections if g.name in COLS),None)
            if not group or any(g.is_solo for g in r.data.collections) and not group.is_solo:
                raise ValueError('请先退出骨骼集合的独显。')
            if getattr(pb,'hide',False) and group.name in ('Arms FK','Arms IK','Legs FK','Legs IK'):
                mode=group.name[-2:]
                limb='手臂' if group.name.startswith('Arms') else '腿'
                side='左' if pb.name.endswith('.L') else '右'
                raise ValueError('先在「匹配与手足」把'+side+limb+'转为 '+mode+'，再选中。本次没有修改动作。')
            if getattr(pb,'hide',False) or getattr(pb.bone,'hide_select',False):
                raise ValueError('该骨骼被单独隐藏或限制选择。请在副本中检查设置。')
            show_controls(c,True)
            if not group.is_visible:group.is_visible=True
            for b in r.pose.bones:
                if b.select and b!=pb:b.select=False
            r.data.bones.active=pb.bone;pb.select=True
            c.scene.sc_bone=pb.name
            redraw(c)
        except (ValueError,RuntimeError,KeyError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}

class STARCAT_OT_match(Operator):
    bl_idname='starcat.match';bl_label='匹配当前姿势并切换';bl_options={'UNDO'}
    limb:StringProperty();side:StringProperty();ik:BoolProperty()
    def execute(self,c):
        try:
            guard(c)
            r,f=model(c)
            use_keys=want_keys(c)
            result=change_limb(r,self.limb,self.side,self.ik,c.scene,use_keys)
            r.data.collections[self.limb+'s'+(' IK' if self.ik else ' FK')].is_visible=True
            redraw(c)
            msg='匹配误差 %.4f 毫米'%result['error_mm']+('，已插帧' if use_keys else '，仅切换当前姿势')
            if 'until' in result:msg+='，到第 %g 帧接回原模式'%result['until']
            self.report({'INFO'} if result['error_mm']<.4 else {'WARNING'},msg)
        except (ValueError,RuntimeError,KeyError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}
def hand_path(r,side):
    from mathutils import Quaternion
    hand=r.pose.bones['Hand'+side]
    goal=r.pose.bones['Arm IK'+side]
    if goal.rotation_mode!='XYZ':return None
    q=Quaternion()
    while hand and hand.name!='Root':
        if hand.rotation_mode!='XYZ':return None
        rest=hand.bone.matrix_local.to_quaternion()
        q=rest @ hand.rotation_euler.to_quaternion() @ rest.conjugated() @ q
        hand=hand.parent
    rest=goal.bone.matrix_local.to_quaternion()
    e=goal.rotation_euler.copy()
    return e,(rest.conjugated() @ q @ rest).dot(e.to_quaternion())

def align_mix(r,side,previous):
    from math import pi,tau
    from mathutils import Euler
    current=hand_path(r,side)
    if not previous or not current:return
    base,sign=previous
    raw,dot=current
    if sign*dot>=0.:return
    # FK and IK must stay on the same quaternion hemisphere relative to each
    # other. Search equivalent XYZ rotations, keeping the closest valid turn.
    x,y,z=raw
    options=[]
    for angles in (raw,(x+pi,pi-y,z+pi)):
        e=Euler([a+tau*round((b-a)/tau) for a,b in zip(angles,base)],'XYZ')
        if sign*dot*e.to_quaternion().dot(raw.to_quaternion())<0.:
            j=max(range(3),key=lambda k:abs(e[k]-base[k]))
            e[j]+=tau if e[j]<base[j] else -tau
        options.append(e)
    r.pose.bones['Arm IK'+side].rotation_euler=min(options,key=lambda e:sum((a-b)**2 for a,b in zip(e,base)))

def restore_pose_modes(r,modes):
    """Fit each preset to the animator's current choice of controls.
    The preset starts in FK for the arms and IK for the legs. If the mode
    differs, match the other set while the preset pose is still evaluated,
    then restore the input weight before writing any animation channels.
    """
    for (kind,side),value in modes.items():
        key='IK '+kind+side
        if float(r[key])==value:continue
        sc_body.match(r,kind,side,kind=='Arm')
        if float(r[key])!=value:
            r[key]=value
            r.update_tag()
    bpy.context.view_layer.update()

class STARCAT_OT_pose(Operator):
    bl_idname='starcat.pose';bl_label='应用姿势';bl_options={'UNDO'}
    name:StringProperty(default='')
    def execute(self,c):
        try:
            guard(c);r,f=model(c);scene=c.scene
            which=self.name or scene.sc_pose_name
            if which not in sc_pose.POSES:raise ValueError('未知姿势。')
            if r.data.pose_position!='POSE':raise ValueError('请先把骨架从静置位置切回姿态位置。')
            skip=set()
            if scene.sc_keep_root:skip.add('Root')
            if not scene.sc_pose_face:skip.add('Look')
            if scene.sc_keep_chains:
                skip.update(b.name for b in pose_bones(r,True) if b.name.startswith('FK-'))
            if want_keys(c):
                check_strips(r,control_paths(r,skip=skip))
                returns=[pose_return(r,k,side,key_time(scene)) for k in LIMBS for side in sc_body.SUFFIX]
                if scene.sc_pose_face:check_strips(f,{prop(k) for k in sc_pose.FACE_KEYS})
            keep={k:r[k] for k in [*sc_dynamics.PARAMS,'Fit skirt','Drape sleeves','Hair release'] if k in r}
            face={k:f[k] for k in sc_pose.FACE_KEYS} if not scene.sc_pose_face else {}
            protected=[]
            for name in skip:
                b=r.pose.bones[name]
                rot={'QUATERNION':'rotation_quaternion','AXIS_ANGLE':'rotation_axis_angle'}.get(b.rotation_mode,'rotation_euler')
                protected.append((b,b.location[:],rot,getattr(b,rot)[:],b.scale[:]))
            if not scene.sc_pose_face:keep['Track eyes']=r['Track eyes']
            modes={(kind,side):float(r['IK '+kind+side])
                   for kind in ('Arm','Leg') for side in sc_body.SUFFIX}
            hands={side:hand_path(r,side) for (kind,side),v in modes.items()
                   if kind=='Arm' and .00001<v<.99999}
            sc_pose.pose(r,f,which,express=scene.sc_pose_face)
            for b,loc,rot,value,scale in protected:
                b.location=loc;setattr(b,rot,value);b.scale=scale
            for ob,contents in [(r,keep),(f,face)]:
                for k,v in contents.items():ob[k]=v
                ob.update_tag()
            restore_pose_modes(r,modes)
            for side,previous in hands.items():align_mix(r,side,previous)
            if want_keys(c):
                keybody(r,key_time(scene),all_chains=True,skip=skip)
                if scene.sc_pose_face:keyface(f,key_time(scene))
                for plan in returns:
                    if plan:refresh_pose_return(r,scene,key_time(scene),plan)
            redraw(c)
            if sc_bake.gettracks(r):self.report({'INFO'},'正在叠加已烘焙的物理层。定稿后请重新烘焙。')
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}
class STARCAT_OT_expression(Operator):
    bl_idname='starcat.expression';bl_label='选择表情或口型';bl_options={'UNDO'}
    name:StringProperty(default='Rest')
    def execute(self,c):
        try:
            guard(c);r,f=model(c)
            channels=sc_pose.FACE_KEYS
            if self.name in VOWELS or self.name in ('Close','LipRest'):
                channels=LIP_KEYS
            elif self.name in MOODS and c.scene.sc_mood_only:
                channels=MOODS
            elif self.name not in MOODS and self.name!='Rest':
                raise ValueError('未找到表情或口型。')
            if want_keys(c):check_strips(f,{prop(k) for k in channels})
            if channels is sc_pose.FACE_KEYS:neutral(f)
            else:
                for k in channels:f[k]=0.
            if self.name in f:f[self.name]=1.
            f.update_tag()
            if want_keys(c):keyface(f,key_time(c.scene),channels)
            redraw(c)
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}
def keylook(r,f,frame):
    keybone(r.pose.bones['Look'],frame)
    keyprop(r,'Track eyes',frame)
    for k in ('GazeX','GazeZ'):keyprop(f,k,frame)

class STARCAT_OT_look(Operator):
    bl_idname='starcat.look';bl_label='视线定位';bl_options={'UNDO'}
    mode:EnumProperty(items=[('AIM','看本帧镜头','按当前帧取样，镜头移动后可再次取样'),
                             ('CENTER','视线归中','关闭目标跟随，保留 Look 的位置')])
    def execute(self,c):
        try:
            from mathutils import Vector
            guard(c);r,f=model(c);s=c.scene
            if want_keys(c):
                check_strips(r,{prop('Track eyes'),r.pose.bones['Look'].path_from_id('location')})
                check_strips(f,{prop('GazeX'),prop('GazeZ')})
            if self.mode=='AIM':
                if not s.camera:raise ValueError('当前场景没有活动摄影机。')
                c.view_layer.update()
                dg=c.evaluated_depsgraph_get()
                cam=s.camera.evaluated_get(dg)
                rig=r.evaluated_get(dg)
                eye=rig.matrix_world @ rig.pose.bones['MCH-Sight'].head
                if cam.data.type=='ORTHO':
                    delta=cam.matrix_world.to_quaternion() @ Vector((0,0,1))
                else:delta=cam.matrix_world.translation-eye
                if delta.length<1.e-5:raise ValueError('相机与头部重合，无法确定视线。')
                target=rig.matrix_world.inverted() @ (eye+.55*delta.normalized())
                b=r.pose.bones['Look']
                plate=b.matrix.copy();plate.translation=target
                b.location=r.convert_space(pose_bone=b,matrix=plate,from_space='POSE',to_space='LOCAL').translation
            r['Track eyes']=float(self.mode=='AIM')
            f['GazeX']=0.;f['GazeZ']=0.;r.update_tag();f.update_tag()
            if want_keys(c):keylook(r,f,key_time(s))
            redraw(c)
            if self.mode=='AIM':self.report({'INFO'},'已采样当前镜头。视角过大时可配合转头。')
        except (ValueError,RuntimeError,KeyError) as ex:
            self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}

class STARCAT_OT_key(Operator):
    bl_idname='starcat.key';bl_label='插入当前帧';bl_options={'UNDO'}
    scope:StringProperty(default='face')
    def execute(self,c):
        try:
            guard(c);r,f=model(c);frame=key_time(c.scene)
            if self.scope in ('face','mouth','eyes','mood','look'):
                group={'face':sc_pose.FACE_KEYS,'mouth':LIP_KEYS,'eyes':EYES,'mood':MOODS,'look':('GazeX','GazeZ')}[self.scope]
                check_strips(f,{prop(k) for k in group})
                if self.scope=='look':check_strips(r,{prop('Track eyes'),r.pose.bones['Look'].path_from_id('location')})
            elif self.scope=='body':check_strips(r,control_paths(r,all_chains=False,skip={'Look'}))
            if self.scope=='face':keyface(f,frame)
            elif self.scope=='mouth':keyface(f,frame,LIP_KEYS)
            elif self.scope=='eyes':keyface(f,frame,EYES)
            elif self.scope=='mood':keyface(f,frame,MOODS)
            elif self.scope=='body':keybody(r,frame,skip={'Look'})
            elif self.scope=='look':keylook(r,f,frame)
            elif self.scope=='selected':
                if c.mode!='POSE' or c.active_object!=r or not c.selected_pose_bones:raise ValueError('先进入操控并选中动画骨骼。')
                picked=[b for b in c.selected_pose_bones if b.id_data==r and sc_pose.managed(b)]
                if not picked:raise ValueError('请选择可见的星辉控制器。自建骨骼请用 Blender 的 I 键插帧。')
                check_strips(r,control_paths(r,picked))
                for b in picked:keybone(b,frame)
                if len(picked)!=len(c.selected_pose_bones):
                    self.report({'INFO'},'已记录所选星辉控制器。自建骨骼请单独按 I 插帧。')
            elif self.scope=='spring':
                check_strips(r,{prop(k) for k in sc_dynamics.PARAMS})
                for k in sc_dynamics.PARAMS:keyprop(r,k,frame)
            elif self.scope=='mix':
                if c.mode!='POSE' or c.active_object!=r or not c.active_pose_bone or 'Spring mix' not in c.active_pose_bone:
                    raise ValueError('先选择一根带物理叠加的 FK 骨。')
                b=c.active_pose_bone
                check_strips(r,{b.path_from_id()+prop('Spring mix')})
                b.keyframe_insert(data_path=prop('Spring mix'),frame=frame,group=b.name)
            elif self.scope=='light':
                lamp=palette(c)
                check_strips(lamp,{prop(k) for k in LIGHT})
                for k in LIGHT:keyprop(lamp,k,frame)
            else:raise ValueError('未指定可用的动画通道。')
            redraw(c)
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}

def limits(s):
    return (s.frame_preview_start,s.frame_preview_end) if s.use_preview_range else (s.frame_start,s.frame_end)
class STARCAT_OT_bake(Operator):
    bl_idname='starcat.bake';bl_label='烘焙物理层';bl_options={'UNDO'}
    task:EnumProperty(items=[('BAKE','烘焙',''),('CLEAR','清除生成层',''),('TOGGLE','切换静音','')])
    def invoke(self,c,event):
        if self.task=='CLEAR':return c.window_manager.invoke_confirm(self,event,title='清除所选物理层？',confirm_text='清除生成层')
        return self.execute(c)
    def execute(self,c):
        s=c.scene;r,_=model(c);group=None if s.sc_family=='ALL' else [s.sc_family]
        try:
            guard(c)
            if self.task=='BAKE':
                lo,hi=limits(s)
                if hi<=lo:raise ValueError('至少要有两帧。')
                loop=s.sc_loop
                speed=int(s.sc_rate)
                if c.window:c.window.cursor_set('WAIT')
                report=sc_bake.bake(r,s,lo,hi,preroll=64 if loop else 23,steps=speed,iterations=4 if speed>=120 else 2,groups=group,loop=loop)
                self.report({'INFO'},'已烘焙 %d 至 %d 帧，用时 %.1f 秒'%(lo,hi,report['total']))
            elif self.task=='CLEAR':
                removed=sc_bake.clear(r,group)
                self.report({'INFO'},'清除 %d 个生成层，保留手动姿势'%len(removed))
            else:
                sc_bake.require_layers(r,group,'TOGGLE')
                tracks=[t for k,t in sc_bake.gettracks(r).items() if group is None or k in group]
                if not tracks:raise ValueError('尚未烘焙这个分组。')
                mute=not all(t.mute for t in tracks)
                for t in tracks:t.mute=mute
            s.frame_set(s.frame_current,subframe=s.frame_subframe)
            redraw(c)
        except Exception as ex:
            self.report({'ERROR'},str(ex));return {'CANCELLED'}
        finally:
            if c.window:c.window.cursor_set('DEFAULT')
        return {'FINISHED'}
class STARCAT_OT_view(Operator):
    bl_idname='starcat.view';bl_label='摄影机与着色预览';bl_options={'UNDO'}
    mode:StringProperty()
    def execute(self,c):
        s=c.scene
        if self.mode=='ink':
            r,f=model(c)
            if not r or not f:return {'CANCELLED'}
            items=[m for o in s.objects if o.type=='MESH' and (o.parent==r or
                   any(x.type=='ARMATURE' and x.object==r for x in o.modifiers))
                   for m in o.modifiers if m.name.startswith(('Contour','Ink'))]
            enable=not any(m.show_render for m in items)
            for mod in items:
                mod.show_render=enable;mod.show_viewport=enable
            self.report({'INFO'},'基础轮廓线已'+('打开' if enable else '关闭'))
        elif self.mode in ('RENDERED','SOLID'):
            for area in c.screen.areas if c.screen else ():
                if area.type!='VIEW_3D':continue
                space=area.spaces.active
                space.shading.type=self.mode
                if self.mode=='SOLID':
                    space.shading.light='FLAT';space.shading.color_type='TEXTURE'
        else:
            if self.mode=='TAKE':
                marks=[m for m in s.timeline_markers if m.camera and m.frame<=s.frame_current]
                cam=max(marks,key=lambda m:m.frame).camera if marks else s.objects.get(s.get('SC original camera',''))
            else:cam=s.objects.get(self.mode)
            if not cam or cam.type!='CAMERA':
                self.report({'WARNING'},'场景中未找到该镜头。')
                return {'CANCELLED'}
            s.camera=cam
            if self.mode=='TAKE' and 'SC film size' in s:
                s.render.resolution_x,s.render.resolution_y=s['SC film size']
            else:
                b=cam.get('frame_units')
                if b is not None:
                    size=max(s.render.resolution_x,s.render.resolution_y)
                    s.render.resolution_x=2*round(.5*size*b[5]/max(b[5],b[6]))
                    s.render.resolution_y=2*round(.5*size*b[6]/max(b[5],b[6]))
            for area in c.screen.areas if c.screen else ():
                if area.type!='VIEW_3D':continue
                space=area.spaces.active
                space.camera=cam
                space.region_3d.view_perspective='CAMERA'
                space.region_3d.view_camera_zoom=0
            if self.mode!='TAKE' and any(m.camera for m in s.timeline_markers):
                self.report({'INFO'},'播放只会按标记切回相机。渲染动画前请点「恢复演示机位与画幅」。')
        redraw(c);return {'FINISHED'}

class StarCatPanel:
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category=TAB
    @classmethod
    def poll(cls,c):
        r,f=model(c)
        return bool(r and f and r.type=='ARMATURE' and r.get('Star Cat Studio'))
class STARCAT_PT_main(StarCatPanel,Panel):
    bl_label='星辉猫娘    /    Star Cat'
    @classmethod
    def poll(cls,c):
        return super().poll(c) or len(actors(c))>1
    def draw(self,c):
        lay=self.layout;s=c.scene
        r,f=model(c)
        if not r or not f:
            lay.label(text='请选择角色的骨架、网格或面部控制。',icon='INFO')
            return
        if len(actors(c))>1:lay.label(text=r.name,icon='ARMATURE_DATA')
        row=lay.row(align=True)
        op(row,'controls','进入操控',enable=True);op(row,'controls','看造型',enable=False)
        if s.tool_settings.use_keyframe_insert_auto:lay.label(text='已随自动插帧记录按钮操作',icon='KEY_HLT')
        else:lay.prop(s,'sc_with_keys',text='应用姿势、表情及切换时插帧')
        lay.prop(s,'sc_pose_name',text='')
        row=lay.row(align=True);row.prop(s,'sc_pose_face',text='含表情')
        op(row,'pose','应用姿势')
        row=lay.row(align=True)
        row.prop(s,'sc_keep_root',text='保留根位置')
        row.prop(s,'sc_keep_chains',text='保留附属件')
        row=lay.row(align=True)
        op(row,'key','身体插帧',scope='body');op(row,'key','所选骨骼插帧',scope='selected')
class STARCAT_PT_face(StarCatPanel,Panel):
    bl_label='表情与口型'
    def draw(self,c):
        r,f=model(c);lay=self.layout
        lay.prop(c.scene,'sc_mood_only',text='切换情绪时保留口型和眼神')
        flow=lay.grid_flow(columns=3,align=True,even_columns=True)
        for k,v in MOODS.items():op(flow,'expression',v,name=k)
        row=lay.row(align=True)
        op(row,'expression','还原浅笑',name='Rest');op(row,'key','面部插帧',scope='face')
        row=lay.row(align=True)
        for k in VOWELS:op(row,'expression',k,name=k)
        op(row,'expression','闭唇',name='Close')
        row=lay.row(align=True)
        op(row,'expression','清空口型',name='LipRest');op(row,'key','仅口型插帧',scope='mouth')
        props(lay,f,{'Blink':'眨眼','JoyEyes':'笑眼','Smile':'微笑','Open':'张口'})
        props(lay,r,{'Track eyes':'跟随 Look'})
        props(lay,f,{'GazeX':'视线左右','GazeZ':'视线上下'})
        row=lay.row(align=True)
        op(row,'look','看本帧镜头',mode='AIM');op(row,'look','视线归中',mode='CENTER')
        op(lay,'key','视线目标与偏移插帧',scope='look')
class STARCAT_PT_moods(StarCatPanel,Panel):
    bl_parent_id='STARCAT_PT_face';bl_label='情绪配比';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        props(self.layout,model(c)[1],MOODS)
        op(self.layout,'key','仅情绪插帧',scope='mood')
class STARCAT_PT_eyes(StarCatPanel,Panel):
    bl_parent_id='STARCAT_PT_face';bl_label='眼睑、瞳孔与眉毛';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        props(self.layout,model(c)[1],EYES)
        op(self.layout,'key','仅眼眉与腮红插帧',scope='eyes')
class STARCAT_PT_lips(StarCatPanel,Panel):
    bl_parent_id='STARCAT_PT_face';bl_label='口型混合';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        props(self.layout,model(c)[1],MOUTH);props(self.layout,model(c)[1],VOWELS)
class STARCAT_PT_body(StarCatPanel,Panel):
    bl_label='匹配与手足';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        r,f=model(c);lay=self.layout
        for lab,side in [('.L','左'),('.R','右')]:
            box=lay.box()
            for kind,label in LIMBS.items():
                row=box.row(align=True)
                value=r['IK '+kind+lab]
                row.label(text=side+label+' · '+('IK' if value>.999 else 'FK' if value<.001 else '混合'))
                op(row,'match','转 IK',side=lab,limb=kind,ik=True);op(row,'match','转 FK',side=lab,limb=kind,ik=False)
            props(box,r,{k+lab:v for k,v in [('Curl','握拳'),('Spread','展指'),('Thumb','拇指'),('Heel lift','抬脚跟')]})
        props(lay,r,{'Fit skirt':'抬腿托裙','Drape sleeves':'抬臂垂袖','Hair release':'抬臂展发'})
class STARCAT_PT_layers(StarCatPanel,Panel):
    bl_label='显示控制器';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        r,_=model(c);lay=self.layout
        row=lay.row(align=True)
        row.prop(c.scene,'sc_bone',text='',icon='VIEWZOOM')
        op(row,'find','选中')
        grid=lay.grid_flow(columns=2,align=True,even_columns=True)
        for k,n in COLS.items():
            g=r.data.collections.get(k)
            if g:grid.prop(g,'is_visible',text=n,toggle=True)
class STARCAT_PT_sim(StarCatPanel,Panel):
    bl_label='物理与风';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        r,f=model(c);s=c.scene;lay=self.layout
        tracks=sc_bake.gettracks(r)
        lay.label(text=('预览范围' if s.use_preview_range else '时间轴')+'  %d – %d'%limits(s))
        lay.prop(s,'sc_family',text='分组');lay.prop(s,'sc_rate',text='精度')
        lay.prop(s,'sc_loop',text='首尾循环，适合循环动作')
        row=lay.row(align=True)
        op(row,'bake','烘焙',task='BAKE');op(row,'bake','静音 / 恢复',task='TOGGLE');op(row,'bake','清除',task='CLEAR')
        lay.label(text='修改参数后请重新烘焙')
        for k,n in GROUPS.items():
            row=lay.row(align=True);t=tracks.get(k)
            props(row,r,{'Motion | '+k:n})
            if t:row.prop(t,'mute',text='',icon='HIDE_ON' if t.mute else 'HIDE_OFF')
        if c.object==r and c.active_pose_bone and 'Spring mix' in c.active_pose_bone:
            props(lay,c.active_pose_bone,{'Spring mix':'当前骨的叠加强度'})
            op(lay,'key','当前骨的物理强度插帧',scope='mix')
        props(lay,r,FX);op(lay,'key','给物理参数插帧',scope='spring')
class STARCAT_PT_render(StarCatPanel,Panel):
    bl_label='镜头与色彩';bl_options={'DEFAULT_CLOSED'}
    def draw(self,c):
        lay=self.layout;s=c.scene
        row=lay.row(align=True)
        op(row,'view','工作预览',mode='SOLID');op(row,'view','渲染预览',mode='RENDERED')
        op(lay,'view','开关基础轮廓线',mode='ink')
        lay.prop(s.render,'film_transparent',text='渲染透明背景')
        flow=lay.grid_flow(columns=2,align=True,even_columns=True)
        for n,label in CAMERAS.items():
            if n in s.objects and s.objects[n].type=='CAMERA' and 'frame_units' in s.objects[n]:
                op(flow,'view',label,mode=n)
        if 'SC original camera' in s:
            if 'SC film size' in s and list(s['SC film size'])!=[s.render.resolution_x,s.render.resolution_y]:
                box=lay.box();box.alert=True
                box.label(text='画幅已变，渲染演示前请恢复。',icon='ERROR')
            op(lay,'view','恢复演示机位与画幅',mode='TAKE')
        light=palette(c)
        if light:
            props(lay,light,LIGHT)
            op(lay,'key','灯光与色彩插帧',scope='light')
        actor,_=model(c)
        m=asset(actor,'SC Ink') or bpy.data.materials.get('Ink · porcelain')
        if m and m.node_tree:
            soften=m.node_tree.nodes.get('View softness')
            if soften:lay.prop(soften.inputs[1],'default_value',text='鼻线柔化',slider=True)
CLASSES=(STARCAT_OT_controls,STARCAT_OT_find,STARCAT_OT_match,STARCAT_OT_pose,STARCAT_OT_expression,STARCAT_OT_look,STARCAT_OT_key,
         STARCAT_OT_bake,STARCAT_OT_view,STARCAT_PT_main,STARCAT_PT_face,STARCAT_PT_eyes,STARCAT_PT_moods,
         STARCAT_PT_lips,STARCAT_PT_body,STARCAT_PT_layers,STARCAT_PT_sim,STARCAT_PT_render)
OPTIONS=('sc_with_keys','sc_pose_face','sc_keep_root','sc_keep_chains','sc_mood_only','sc_pose_name','sc_family','sc_loop','sc_rate','sc_bone')
def unregister():
    for cls in reversed(CLASSES):
        found=getattr(bpy.types,cls.__name__,None)
        if found:
            try:bpy.utils.unregister_class(found)
            except (ValueError,RuntimeError):pass
    for key in OPTIONS:
        if hasattr(bpy.types.Scene,key):delattr(bpy.types.Scene,key)
def register():
    unregister()
    T=bpy.types.Scene
    T.sc_bone=StringProperty(name='查找控制骨',description='输入骨名、部位或粘贴从位置图复制的名称',
                             search=bone_options,default='Hips',options={'SKIP_SAVE'})
    T.sc_with_keys=BoolProperty(name='记录按钮操作',default=False)
    T.sc_pose_face=BoolProperty(default=True)
    T.sc_keep_root=BoolProperty(default=True,description='应用姿势时保留 Root 的位置和朝向，并跳过它的插帧。要回到原点可取消勾选。')
    T.sc_keep_chains=BoolProperty(default=False,description='应用姿势时保留手动调整的头发、耳朵、尾巴、裙袖和垂饰，不改这些控制器的曲线。')
    T.sc_mood_only=BoolProperty(default=False,description='开启时六个表情按钮只替换情绪权重，保留眼眉、脸红、视线和嘴部手调值。还原浅笑始终重置整张脸。')
    T.sc_pose_name=EnumProperty(items=[(k,v,k) for k,v in sc_pose.POSES.items()],default='Listen')
    T.sc_family=EnumProperty(items=[('ALL','全部','')]+[(k,v,k) for k,v in GROUPS.items()],default='ALL')
    T.sc_loop=BoolProperty(default=False)
    T.sc_rate=EnumProperty(items=[('60','草稿 · 60 Hz',''),('120','成片 · 120 Hz','')],default='120')
    for cls in CLASSES:bpy.utils.register_class(cls)
    for s in bpy.data.scenes:
        if s.get('SC clip') and not s.is_property_set('sc_loop'):s.sc_loop=bool(s.get('SC cyclic'))
    for screen in bpy.data.screens:
        if screen.name not in ('Layout','Scripting','Animation','布局','脚本','动画'):continue
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.show_region_ui=True
                for reg in area.regions:
                    if reg.type=='UI':
                        try:reg.active_panel_category=TAB
                        except (AttributeError,RuntimeError):pass
                area.tag_redraw()
if __name__=='__main__':register()

