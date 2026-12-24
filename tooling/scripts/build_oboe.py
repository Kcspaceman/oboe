"""Compose sources and fixtures; build a package with matching immutable identity."""
from __future__ import annotations
import argparse, hashlib, json, wave
from compile_newton import compile_probe
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
from compile_newton import compile_project

def build(publish=True, release=None, release_info=None):
    from reduce_fixture import reduce_html_file
    from wire_v2 import encode
    import oboe_limits as limits
    if release is None:
        release = publish
    directory=ROOT/'newton/tntk';generated=directory/'generated';generated.mkdir(exist_ok=True)
    if release_info is None:
        release_info=json.loads((directory/'release.json').read_text(encoding='utf-8'))
    modules=['Icon.newt','Memory.newt','Diagnostics.newt','Sound.newt','Wire.newt','URL.newt','Layout.newt','Cache.newt','Core.newt','Http.newt','Html.newt','Raster.newt','Gif.newt','Transport.newt','Figures.newt','Bookmarks.newt','Preview.newt','Packages.newt','Updates.newt','Ink.newt','Benchmark.newt','Discovery.newt','Main.newt']
    modules=[name for name in modules if (directory/name).exists()]
    sources=[(directory/name).read_text(encoding='utf-8') for name in modules]
    manifest_path=generated/'manifest.json'
    manifest_path.unlink(missing_ok=True)
    fixture_data=[];image_data={}
    fixture_root=ROOT/'fixtures/sites'
    inputs=[(ROOT/'fixtures/release/home.html','basic-html/index.html')] if release else [
        (path,path.relative_to(fixture_root).as_posix()) for path in sorted(fixture_root.rglob('*.html'))]
    for path, name in inputs:
        doc=reduce_html_file(path,source_url='http://fixtures.local/'+name)
        fixture_data.append([doc['sourceURL'],encode(doc)])
        for image in ([doc['selectedImage']] if doc.get('selectedImage') else [])+doc.get('alternateImages',[]):
            if image and image['src'].startswith('http://fixtures.local/raster/'):
                relative=image['src'].removeprefix('http://fixtures.local/raster/')
                asset=(ROOT/'fixtures/raster'/relative).resolve()
                if asset.is_relative_to(ROOT/'fixtures/raster') and asset.suffix=='.gif' and asset.is_file():
                    data=asset.read_bytes()
                    if len(data)>limits.IMAGE_BYTES:raise ValueError('Bundled image exceeds limit')
                    image_data[image['src']]=data
    # NEWT0 reads UTF-8 source; its legacy \u mode is not JSON's escape syntax.
    def ns(s): return json.dumps(s,ensure_ascii=False)
    constants='kOboeLimits := {'+','.join(f'{k.lower()}:{v}' for k,v in vars(limits).items() if k.isupper() and isinstance(v,int))+'};\n'
    constants+='kOboeRelease := {number:'+str(release_info['releaseNumber'])+',version:'+ns(release_info['version'])+'};\n'
    sound_path=ROOT/'newton/assets/welcome-ink-flourish-brisk.wav'
    with wave.open(str(sound_path),'rb') as sound:
        if (sound.getnchannels(),sound.getsampwidth(),sound.getframerate(),sound.getcomptype())!=(1,1,11025,'NONE'):
            raise ValueError('Welcome sound must be unsigned 8-bit mono PCM at 11025 Hz')
        original=sound.readframes(sound.getnframes())
    if not 0<len(original)<=44100:raise ValueError('Welcome sound exceeds four seconds')
    # Production WAV already has half amplitude baked in. Copy its exact bytes;
    # never normalize it or alter the OS volume/mute to play this effect.
    welcome=original
    frames=[]
    for start in range(0,len(welcome),22050):
        samples=welcome[start:start+22050]
        frames.append("{sndFrameType:'simpleSound,samples:MakeBinaryFromHex(\""+samples.hex()+"\",'samples),samplingRate:11025,compressionType:0,dataType:8,count:"+str(len(samples))+"}")
    constants+='kOboeWelcomeSounds := ['+','.join(frames)+'];\n'
    defaults=json.loads((directory/'default-bookmarks.json').read_text(encoding='utf-8'))
    constants+='kOboeDefaultBookmarks := ['+','.join('{title:'+ns(item['title'])+',url:'+ns(item['url'])+
        ',group:'+ns(item['group'])+',menuTitle:'+ns(item.get('menuTitle',item['title']))+'}' for item in defaults)+'];\n'
    # Package the artwork as a native 4-bit OBI2 raster. No GIF decode or network on Home.
    banner = b''
    if release:
        from fetch_document import image_bytes
        banner=image_bytes((ROOT/'fixtures/release/welcome.png').read_bytes(),312,120,reading=True)
    constants+="kOboeWelcome := MakeBinaryFromHex(\""+banner.hex()+"\",'binary);\n" if banner else "kOboeWelcome := nil;\n"
    from html.entities import name2codepoint
    entities=dict(name2codepoint,apos=39,AMP=38,LT=60,GT=62,QUOT=34)
    constants+='kOboeEntities := ['+','.join('['+ns(k)+','+str(v)+']' for k,v in sorted(entities.items()))+'];\n'
    fixtures='kOboeFixtures := ['+','.join('['+ns(url)+','+ns(wire)+']' for url,wire in fixture_data)+'];\n'
    fixtures+='kOboeImages := ['+','.join('['+ns(url)+',MakeBinaryFromHex("'+data.hex()+'",\'binary)]' for url,data in sorted(image_data.items()))+'];\n'
    compiler=ROOT/'tooling/vendor/tntk/build-windows/tntk.exe'
    compiler_sha=hashlib.sha256(compiler.read_bytes()).hexdigest()
    platform_sha=hashlib.sha256((compiler.parent.parent/'examples/native/Newton 2.1').read_bytes()).hexdigest()
    digest=hashlib.sha256((constants+fixtures+''.join(sources)+compiler_sha+
                         platform_sha+(directory/'Oboe.nprj').read_text()+
                         Path(__file__).read_text()).encode()).hexdigest()[:12]
    preamble='kAppSymbol := \'|Oboe:OpenAI|;\nkAppLabel := "Oboe";\nkBuildID := '+ns(digest)+';\n'
    (generated/'Main.newt').write_text(preamble+constants+fixtures+'\n'.join(sources),encoding='utf-8')
    project=directory/'Oboe.nprj'
    pkg=compile_project(project)
    # TNTK emits version 1 for every package. Give desktop installers
    # the same monotonic version number as the update manifest.
    binary=bytearray(pkg.read_bytes())
    if binary[:8] != b'package0' or len(binary)<32:
        raise RuntimeError('Unexpected Newton package header')
    if release:
        binary[16:20]=release_info['releaseNumber'].to_bytes(4,'big')
        pkg.write_bytes(binary)
    if pkg.stat().st_size>limits.PACKAGE_BYTES: raise RuntimeError('Package exceeds 3 MiB')
    manifest={'buildID':digest,'nativePackageVersion':int.from_bytes(binary[16:20],'big'),'appSymbol':'Oboe:OpenAI','packageName':'Oboe:kcupit:Browser','creator':'kcupit','package':str(pkg),'bytes':pkg.stat().st_size,
              'sha256':hashlib.sha256(pkg.read_bytes()).hexdigest(),'wireVersion':2,'modules':modules,'compilerSHA256':compiler_sha,
              'profile':'release' if release else 'regression',
              'platformSHA256':platform_sha,
              'welcomeSound':{'name':'Ink flourish — brisk','seconds':len(welcome)/11025,'sampleRate':11025,'bits':8,'gain':0.5,'gainBakedIntoWAV':True,
                              'samples':len(welcome),'sourceSHA256':hashlib.sha256(sound_path.read_bytes()).hexdigest(),
                              'pcmSHA256':hashlib.sha256(welcome).hexdigest()},
              'scope':'MP2100 browser: direct HTTP/GIF, helper HTTP/HTTPS and GIF/PNG/JPEG; MP2000 deferred'}
    manifest.update({k:release_info[k] for k in ('releaseNumber','version','notes')})
    manifest_path.write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest),flush=True)
    if publish and (ROOT/'tooling/scripts/deliver_oboe.py').is_file():
        from deliver_oboe import deliver
        deliver(manifest)
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--probe',type=Path)
    parser.add_argument('--no-publish',action='store_true',help='Build locally when the delivery share is unavailable')
    parser.add_argument('--release',action='store_true',help='Build the release profile even with --no-publish')
    args=parser.parse_args()
    if args.probe:
        print(compile_probe(args.probe))
    else:
        build(publish=not args.no_publish,release=args.release or not args.no_publish)
