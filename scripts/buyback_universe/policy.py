"""Assignment fixed at intake, not selected for performance on future test days."""
from .registry import SYMBOLS
CONTROLS=('SKY','OLY','AVNT')
def mechanism(symbol,kind):
    if symbol in ('LINK','TITANX','X28') and kind=='linked':
        return 'auction' if symbol=='LINK' else 'multi'
    if symbol in SYMBOLS:return 'operator'
    groups={
        'cooldown':'OLY SKY TITANX X28 INFX CC DNA HEDGE HORIZON HYDRA MKR PSTR SHOGUN STAX',
        'scheduled':'AVNT PENDLE',
        'twap':'MOR GNO ETHFI OGN',
        'auction':'AJNA INV OHM RSR SWELL UNI',
        'balance':'GONE BIT BLACKSHEEP RAINBOWHOOD RHSTONK FAZE OVER SDEX SHIB',
        'multi':'FWA TORUS SUSHI ELCAS EKUBO',
        'operator':'AAVE ARROWFARM COW FLUID JUP LDO LINK MNDE PACKD PUMP RAY REZ USOCKS',
        'discretionary':'YFI'}
    return next((k for k,v in groups.items() if symbol in v.split()),'other')
