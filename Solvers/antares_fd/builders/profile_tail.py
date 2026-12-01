"""Transição curva com CP importado do OpenRocket e lift Barrowman do RocketPy.

A curva de raio é preservada para desenho. O declive normal depende das áreas
extremas; a posição de aplicação usa o cálculo do perfil original, sem trocar
uma transição elipsoidal por um cone. Não acrescenta arrasto à curva global.
"""
import numpy as np
from rocketpy import Tail, StochasticTail
from antares_fd.config.exceptions import ConfigurationError


class ProfileTail(Tail):
    """Tail com geometria amostrada e centro de pressão local explícito em SI."""
    def __init__(self, top_radius, bottom_radius, length, rocket_radius, *, cp_local_m, profile_points, name='ProfileTail'):
        points = np.asarray(profile_points,dtype=float)
        if (not np.isfinite([top_radius,bottom_radius,length,rocket_radius,cp_local_m]).all()
                or min(top_radius,bottom_radius,length,rocket_radius) <= 0
                or not 0 <= cp_local_m <= length):
            raise ConfigurationError('Geometria/CP inválidos para transição curva')
        if (points.ndim != 2 or points.shape[1] != 2 or len(points)<3 or not np.isfinite(points).all()
                or np.any(np.diff(points[:,0])<=0) or np.any(points[:,1]<=0)
                or not np.allclose(points[[0,-1]],[[0,top_radius],[length,bottom_radius]],rtol=0,atol=1e-9)):
            raise ConfigurationError('Perfil deve cobrir comprimento e raios declarados, em ordem crescente')
        self.profile_points = points.tolist()
        self.cp_local_m = float(cp_local_m)
        super().__init__(top_radius,bottom_radius,length,rocket_radius,name=name)

    def evaluate_center_of_pressure(self):
        """Use o CP local documentado, calculado no perfil original."""
        self.cpx,self.cpy,self.cpz = 0.,0.,self.cp_local_m
        self.cp = (self.cpx,self.cpy,self.cpz)

    def evaluate_shape(self):
        """Forneça o perfil original ao desenho RocketPy, mantendo as unidades SI."""
        points = np.asarray(self.profile_points)
        self.shape_vec = [points[:,0],points[:,1]]

    def evaluate_geometrical_parameters(self):
        """Calcule área molhada e geratriz do perfil amostrado, sem usar um cone."""
        points=np.asarray(self.profile_points)
        segments=np.sqrt(np.sum(np.diff(points,axis=0)**2,axis=1))
        self.slant_length=float(np.sum(segments))
        self.surface_area=float(np.sum(np.pi*(points[:-1,1]+points[1:,1])*segments))
        self.evaluate_shape()

    def to_dict(self, **kwargs):
        """Preserve perfil e CP em serializações de resultados e Monte Carlo."""
        result = super().to_dict(**kwargs)
        result.update(cp_local_m=self.cp_local_m,profile_points=self.profile_points)
        return result

    @classmethod
    def from_dict(cls,data):
        """Restaure a superfície sem reduzir a geometria a um cone."""
        return cls(**{k:data[k] for k in ('top_radius','bottom_radius','length','rocket_radius','cp_local_m','profile_points','name')})


class StochasticProfileTail(StochasticTail):
    """Transfira uma superfície fixa para Monte Carlo preservando seu perfil/CP."""
    def __init__(self,tail):
        super().__init__(tail)
        self.imported_tail = tail

    def create_object(self):
        """Crie a superfície do caso; parâmetros geométricos permanecem fixos."""
        base = super().create_object()
        source = self.imported_tail
        if not np.allclose([base.top_radius,base.bottom_radius,base.length],
                           [source.top_radius,source.bottom_radius,source.length],rtol=0,atol=1e-12):
            raise ConfigurationError('Dispersão geométrica de perfil curvo exige regenerar seu CP')
        return ProfileTail(base.top_radius,base.bottom_radius,base.length,base.rocket_radius,
                           cp_local_m=source.cp_local_m,profile_points=source.profile_points,name=source.name)
