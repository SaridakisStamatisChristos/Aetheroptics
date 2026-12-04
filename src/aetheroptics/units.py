import math
from .errors import DomainError
_LENGTH={"m":1.,"mm":1e-3,"um":1e-6,"µm":1e-6,"nm":1e-9}
_ANGLE={"rad":1.,"deg":math.pi/180}

def to_si(value,unit):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise DomainError("finite numeric quantity required")
    factor=(_LENGTH|_ANGLE).get(unit)
    if factor is None:raise DomainError("unknown unit")
    answer=value*factor
    if not math.isfinite(answer):raise DomainError("unit conversion overflow")
    return answer

def from_si(value,unit):
    factor=(_LENGTH|_ANGLE).get(unit)
    if factor is None:raise DomainError("unknown unit")
    return to_si(value,"m")/factor
