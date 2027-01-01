import json,struct,numpy as np,DracoPy
def read_glb(fn):
    b=open(fn,'rb').read()
    jl=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+jl])
    off=20+jl; bl=struct.unpack('<I',b[off:off+4])[0]; bin_=b[off+8:off+8+bl]
    out={}
    for nd in j['nodes']:
        m=j['meshes'][nd['mesh']]; pr=m['primitives'][0]
        dr=pr.get('extensions',{}).get('KHR_draco_mesh_compression')
        if dr is None:   # plain glb (mri-her-frame / mri-her-soft write these): POSITION + indices accessors
            def acc(ai,dt,nc):
                a=j['accessors'][ai]; bv=j['bufferViews'][a['bufferView']]; o=bv.get('byteOffset',0)+a.get('byteOffset',0)
                return np.frombuffer(bin_,dtype=dt,count=a['count']*nc,offset=o)
            V=acc(pr['attributes']['POSITION'],np.float32,3).reshape(-1,3).copy()
            ia=j['accessors'][pr['indices']]; F=acc(pr['indices'],{5125:np.uint32,5123:np.uint16,5121:np.uint8}[ia['componentType']],1).astype(np.uint32).reshape(-1,3)
            out[nd['name']]=(V,F); continue
        bv=j['bufferViews'][dr['bufferView']]
        o=bv.get('byteOffset',0)
        d=DracoPy.decode(bin_[o:o+bv['byteLength']])
        out[nd['name']]=(np.array(d.points,dtype=np.float32),np.array(d.faces,dtype=np.uint32).reshape(-1,3))
    return j,out
def write_glb(fn,meshes,gen='body-person',qbits=14):
    nodes=[];ms=[];acc=[];bvs=[];blob=bytearray()
    for i,(n,V,F) in enumerate(meshes):
        V=np.asarray(V,dtype=np.float32); F=np.asarray(F,dtype=np.uint32).reshape(-1,3)
        # weld points at the same place, drop faces with a repeated corner: Draco decodes an unwelded mesh with a different point count than it was given, so a light copy could decode bigger than the fine one
        U,inv=np.unique(V,axis=0,return_inverse=True); inv=np.asarray(inv).reshape(-1)
        if len(U)<len(V):
            F=inv[F].astype(np.uint32); V=U.astype(np.float32); F=F[(F[:,0]!=F[:,1])&(F[:,1]!=F[:,2])&(F[:,0]!=F[:,2])]
            used=np.unique(F); remap=np.zeros(len(V),dtype=np.uint32); remap[used]=np.arange(len(used),dtype=np.uint32); V=V[used]; F=remap[F]
        enc=DracoPy.encode(V,np.asarray(F,dtype=np.uint32).reshape(-1,3),quantization_bits=qbits,compression_level=7)
        while len(blob)%4: blob.append(0)
        bvs.append({'buffer':0,'byteOffset':len(blob),'byteLength':len(enc)}); blob+=enc
        acc.append({'componentType':5126,'count':int(len(V)),'type':'VEC3','min':[float(x) for x in V.min(0)],'max':[float(x) for x in V.max(0)]})
        acc.append({'componentType':5125,'count':int(len(F)*3),'type':'SCALAR'})
        ms.append({'name':n,'primitives':[{'attributes':{'POSITION':2*i},'indices':2*i+1,'material':0,'extensions':{'KHR_draco_mesh_compression':{'bufferView':i,'attributes':{'POSITION':0}}}}]})
        nodes.append({'name':n,'mesh':i})
    while len(blob)%4: blob.append(0)
    j={'asset':{'version':'2.0','generator':gen},'extensionsUsed':['KHR_draco_mesh_compression'],'extensionsRequired':['KHR_draco_mesh_compression'],'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':ms,'materials':[{'doubleSided':True}],'accessors':acc,'bufferViews':bvs,'buffers':[{'byteLength':len(blob)}]}
    js=json.dumps(j,separators=(',',':')).encode()
    while len(js)%4: js+=b' '
    tot=12+8+len(js)+8+len(blob)
    open(fn+'.tmp','wb').write(b'glTF'+struct.pack('<II',2,tot)+struct.pack('<I',len(js))+b'JSON'+js+struct.pack('<I',len(blob))+b'BIN\0'+bytes(blob))
    import os; os.replace(fn+'.tmp',fn)
