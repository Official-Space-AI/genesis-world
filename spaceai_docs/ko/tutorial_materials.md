# 튜토리얼: 초탄성 재료와 응력

초탄성 모델마다 고무 정육면체를 하나씩 바닥에 놓고, 응력을 읽어 정적 평형과 비교합니다. 전체 스크립트는
`examples/deformable/hyperelastic_materials.py`입니다.

## 1. 모델과 계수 고르기

세 모델은 변형 에너지의 계수와 푸아송 비 `nu`를 받습니다. 재료는 계수로부터 미소 변형 전단 탄성계수 mu0를 계산하고 영률을
`E = 2 * mu0 * (1 + nu)`로 정하므로, 사용자는 이 모델들에 `E`를 넣지 않습니다.

| 모델 | 계수 | 미소 변형 전단 탄성계수 mu0 |
|---|---|---|
| `gs.materials.FEM.Yeoh` | `c10`, `c20`, `c30` (Pa) | 2 c10 |
| `gs.materials.FEM.MooneyRivlin` | `c10`, `c01` (Pa) | 2 (c10 + c01) |
| `gs.materials.FEM.Ogden` | `mus` (3개, Pa), `alphas` (3개) | 0.5 sum mu_p alpha_p |

아래 세 재료는 mu0가 모두 40 kPa입니다. 작은 변형에서는 비슷하게, 큰 변형에서는 다르게 움직입니다.

```python
materials = {
    "Yeoh": gs.materials.FEM.Yeoh(c10=2e4, c20=-1e3, c30=1e2, nu=0.3, rho=1000.0),
    "Mooney-Rivlin": gs.materials.FEM.MooneyRivlin(c10=1.5e4, c01=5e3, nu=0.3, rho=1000.0),
    "Ogden": gs.materials.FEM.Ogden(mus=(3.7e4, 1e3, -1e3), alphas=(2.0, 4.0, -2.0), nu=0.3, rho=1000.0),
}
```

실제 재료의 측정값에 맞춘 계수도 같은 방식으로 넣습니다. 검증 페이지에 Treloar의 고무 측정값에 맞춘 모델별 계수가
있습니다.

## 2. explicit FEM 솔버로 장면 만들기

기본 솔버인 explicit FEM 솔버가 세 모델을 돌립니다. 서브스텝은 강성과 요소 크기에 맞게 짧아야 합니다.

```python
import genesis as gs

gs.init(backend=gs.cpu, precision="64")
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10, gravity=(0.0, 0.0, -9.81)),
    fem_options=gs.options.FEMOptions(damping=20.0),
)
scene.add_entity(gs.morphs.Plane())
cubes = {
    name: scene.add_entity(
        morph=gs.morphs.Box(size=(0.1, 0.1, 0.1), pos=(0.3 * i, 0.0, 0.07)),
        material=material,
    )
    for i, (name, material) in enumerate(materials.items())
}
scene.build()
for _ in range(60):
    scene.step()
```

## 3. 응력 읽기

각 getter는 현재 꼭짓점 위치에서 계산한 값을 요소마다 하나씩 돌려줍니다.

```python
cube = cubes["Ogden"]
sigma = cube.get_cauchy_stress()  # (n_elements, 3, 3), Pa, 월드 좌표계
von_mises = cube.get_von_mises_stress()  # (n_elements,), Pa
F = cube.get_deformation_gradient()  # (n_elements, 3, 3)
```

병렬 환경이 있는 장면은 첫 축에 환경이 붙습니다. `elements_idx_local`과 `envs_idx`로 일부만 고를 수 있습니다.

## 4. 정적 평형과 비교하기

정지 상태에서 수직 응력의 체적 평균은 바닥 위 무게와 평형을 이룹니다. 질량 중심 높이를 `z_c`라 하면 `-rho * g * z_c`
입니다.

```python
verts_pos = cube.get_verts_pos()
elements_pos = verts_pos[cube.get_el2v()]
elements_vol = (elements_pos[:, :3] - elements_pos[:, 3:]).det().abs() / 6.0
com_z = (elements_pos.mean(dim=-2)[:, 2] * elements_vol).sum() / elements_vol.sum()
sigma_zz_mean = (cube.get_cauchy_stress()[:, 2, 2] * elements_vol).sum() / elements_vol.sum()
print(sigma_zz_mean, -1000.0 * 9.81 * com_z)
```

모델마다 두 값이 일치합니다. 예제를 실행하면 정육면체마다 높이, 이 비교, 최대 von Mises 응력을 출력합니다.

```bash
python examples/deformable/hyperelastic_materials.py
```

## 한계

* implicit FEM 솔버와 이를 쓰는 SAP coupler는 세 모델을 각 서브스텝 시작의 에너지 Hessian으로 풉니다. 음의 고윳값은
  0으로 둡니다. 풀이는 모델의 정확한 응력과 평형을 맞추고, 고윳값을 자른 Hessian은 반복의 방향만 정합니다. implicit
  솔버는 세 모델을 미분하지 않으므로, `requires_grad` 장면은 explicit 솔버를 씁니다.
* 뒤집힌 요소(J <= 0)는 응력이 NaN이 되고, 솔버가 오류 장치로 이를 알립니다.
* 거의 비압축성인 재료(nu가 0.5에 가까움)는 explicit 솔버에서 훨씬 짧은 서브스텝이 필요합니다.
* explicit 솔버의 속도 감쇠 `damping`은 서브스텝마다 탄성력에만 곱해지고 중력에는 곱해지지 않습니다. 그래서 정지한
  물체는 무게의 exp(damping × 서브스텝)배를 받칩니다. damping 30, 서브스텝 2e-4 s에서는 0.6% 더 받칩니다.
