"""Apply a small, auditable experiment to an exact upstream source checkout.
No installation, downloads, game files or Steam settings are touched.
"""
import argparse, pathlib, shutil, subprocess

PIN='90d9568d576d93ebb2d6c1c207596d21e9900651'
INCLUDE='#include "FfxApi_Dx12.h"'
BEFORE='    if (evalResult == NVSDK_NGX_Result_Success)\n        return FFX_API_RETURN_OK;'
AFTER='''    if (evalResult == NVSDK_NGX_Result_Success)
    {
        DeckBildProbe::Observe(dispatchDesc->renderSize.width, dispatchDesc->renderSize.height,
            dispatchDesc->upscaleSize.width, dispatchDesc->upscaleSize.height,
            dispatchDesc->color.resource != nullptr, dispatchDesc->depth.resource != nullptr,
            dispatchDesc->motionVectors.resource != nullptr, dispatchDesc->exposure.resource != nullptr,
            reactive != nullptr);
        return FFX_API_RETURN_OK;
    }'''
def instrument(src):
    if src.count(INCLUDE)!=1 or src.count(BEFORE)!=1 or 'DeckBildProbe' in src:
        raise ValueError('unexpected upstream layout')
    return src.replace(INCLUDE,INCLUDE+'\n#include "DeckBildProbe.h"',1).replace(BEFORE,AFTER,1)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('checkout',type=pathlib.Path)
    args=parser.parse_args()
    root=args.checkout.resolve()
    head=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if head!=PIN:raise SystemExit('unexpected upstream commit')
    if subprocess.check_output(['git','-C',str(root),'status','--porcelain'],text=True).strip():
        raise SystemExit('checkout must be clean')
    source=root/'OptiScaler/inputs/FfxApi_Dx12.cpp'
    target=source.with_name('DeckBildProbe.h')
    if target.exists():raise SystemExit('probe already exists')
    new=instrument(source.read_text(encoding='utf-8-sig'))
    shutil.copyfile(pathlib.Path(__file__).with_name('DeckBildProbe.h'),target)
    source.write_text(new,encoding='utf-8')
    print('Instrumented source only; no binary has been built or installed.')
if __name__=='__main__':main()
