# 튜토리얼: 물리 정답과 함께 쥐기 기록하기

Franka 팔이 말랑한 정육면체를 쥐고 들어 올리는 장면을 기록합니다. 각 샘플에는 카메라 영상과 정육면체의 응력, 변형, 접촉력이
한 시간축 위에 담깁니다. 전체 스크립트는 `examples/sensors/grasp_data_franka.py`입니다.

먼저 레코더의 선택 의존성을 설치합니다.

```bash
pip install -e ".[grasp]"
```

## 1. 강체 손가락이 잡을 수 있는 말랑한 물체

강체 geom은 FEM 엔티티의 표면 꼭짓점을 밉니다. 그래서 손가락이 여러 꼭짓점에 닿을 때까지 물체 표면을 잘게 나눕니다. 잘게
나눈 메시는 요소가 작아서, 보통의 시간 간격에서는 implicit FEM 솔버로 돌립니다.

```python
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10),
    fem_options=gs.options.FEMOptions(use_implicit_solver=True),
)
scene.add_entity(gs.morphs.Plane())
cube = scene.add_entity(
    morph=gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.65, 0.0, 0.025), nobisect=False, maxvolume=2e-6),
    material=gs.materials.FEM.Yeoh(c10=1.7e4, c20=-5e2, c30=1e2, nu=0.45, rho=1000.0),
)
franka = scene.add_entity(
    morph=gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"),
    material=gs.materials.Rigid(coup_friction=1.0),
)
```

## 2. 접촉 센서

`gs.sensors.DeformableContact`는 FEM 엔티티 하나의 꼭짓점마다 강체 geom이 준 힘을 스텝 평균으로 읽습니다.

```python
contact = scene.add_sensor(gs.sensors.DeformableContact(entity_idx=cube.idx))
```

`contact.read()`는 엔티티 꼭짓점 순서대로 꼭짓점마다 값이 하나씩인 텐서 네 개를 돌려줍니다.

| 항목 | 단위 | 뜻 |
|---|---|---|
| `force` | N | 강체 geom이 꼭짓점에 준 힘, 월드 좌표계 |
| `normal_force` | N | 그중 접촉 법선 방향 성분 |
| `pressure` | Pa | 수직력을, 접촉한 인접 표면 삼각형 넓이의 1/3로 나눈 값 |
| `slip_ratio` | - | 접선력을 마찰이 버틸 수 있는 최대값으로 나눈 값: 0 고착, 1 미끄러짐 |

## 3. 레코더

`gs.recorders.GraspDataFile`은 배열 dict를 돌려주는 함수를 주기적으로 부릅니다. 중첩 dict는 HDF5 그룹이 되고, 센서
판독값 같은 named tuple은 필드의 dict로 취급됩니다.

```python
camera = scene.add_camera(res=(320, 240), pos=(1.0, -0.6, 0.5), lookat=(0.65, 0.0, 0.05), fov=40, GUI=False)
scene.add_recorder(
    data_func=lambda: {
        "camera": dict(zip(("rgb", "depth", "segmentation"), camera.render(rgb=True, depth=True, segmentation=True))),
        "cube": {
            "verts_pos": cube.get_verts_pos(),
            "cauchy_stress": cube.get_cauchy_stress(),
            "von_mises_stress": cube.get_von_mises_stress(),
            "deformation_gradient": cube.get_deformation_gradient(),
            "contact": contact.read(),
        },
        "franka": {"qpos": franka.get_qpos()},
    },
    rec_options=gs.recorders.GraspDataFile(
        filename="out/grasp_data.h5",
        hz=20.0,
        metadata={"object": "cube, 0.05 m", "material": {"model": "yeoh", "c10": 1.7e4, "nu": 0.45}},
    ),
)
scene.build()
```

레코더는 샘플이 오는 대로 쓰고 `scene.stop_recording()`에서 파일을 닫습니다. `out/grasp_data.h5` 옆의
`out/grasp_data.yaml`에는 dataset마다 모양과 dtype, 샘플 수, 샘플 간격, Genesis 버전, 메타데이터가 적힙니다.

## 4. 쥐기를 실행하고 파일 읽기

예제는 손가락을 정육면체 양옆으로 2.5 mm씩 닫은 뒤 들어 올립니다.

```bash
python examples/sensors/grasp_data_franka.py --gpu
```

```python
import h5py

with h5py.File("out/grasp_data.h5") as f:
    t = f["time"][:]
    grip_force = f["cube/contact/normal_force"][:].sum(axis=-1)
    rgb = f["camera/rgb"][-1]
```

## 5. coupler 고르기

접촉을 푸는 coupler에 따라 센서 압력의 쓸모가 달라집니다.

* 기본인 legacy coupler는 힘의 합과 마찰을 맞게 냅니다. 서브스텝 안에서 꼭짓점을 geom 표면에 멈춰 세우므로 꼭짓점 주변
  압력은 서브스텝과 메시에 따라 달라집니다. 얼마나 세게보다는 어디가 더 눌렸는지를 알려 줍니다.
* SAP coupler는 접촉을 물체의 탄성과 함께 풀어 압력 분포를 냅니다. implicit FEM 솔버가 필요하고, 이 솔버는
  `stable_neohookean`을 뺀 모든 FEM 모델을 돌립니다.

```python
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10),
    fem_options=gs.options.FEMOptions(use_implicit_solver=True),
    coupler_options=gs.options.SAPCouplerOptions(),
)
```

SAP coupler에서 바닥과의 접촉 마찰계수는 FEM 재료의 `friction_mu`이고, 센서는 바닥도 강체 geom으로 셉니다. 검증
페이지에서 구를 블록에 눌렀을 때 두 coupler를 Hertz 해와 비교합니다.

## 6. MPM 엔티티로 만든 부드러운 음식

legacy coupler에서는 같은 센서가 MPM 엔티티의 입자를 읽습니다. 두부, 또는 손가락 자국이 남는 반죽 같은 부드러운
물체에 씁니다.

```python
tofu = scene.add_entity(
    morph=gs.morphs.Box(size=(0.04, 0.04, 0.04), pos=(0.65, 0.0, 0.02)),
    material=gs.materials.MPM.Elastic(E=3e4, nu=0.3, rho=1050.0),
)
contact = scene.add_sensor(gs.sensors.DeformableContact(entity_idx=tofu.idx))
```

`contact.read()`는 같은 네 텐서를 입자마다 하나씩 돌려줍니다. 입자에 걸린 힘의 합은 손가락이 물체에 가한 힘과 같고,
압력은 접촉한 각 입자의 수직 응력입니다. 입자 하나의 힘은 MPM 솔버의 격자에 따라 달라지므로, 한 입자만 보지 말고 영역에
걸쳐 더해서 씁니다. `examples/sensors/mpm_contact_franka.py` 예제는 Franka 팔로 두부나 반죽 블록을 들어 올립니다.

손가락마다 물체가 주는 힘, 즉 실제 그리퍼 손가락의 힘센서가 재는 값을 읽으려면 손가락 링크마다 `DeformableContactForce`
센서를 붙입니다.

```python
left_finger = scene.add_sensor(
    gs.sensors.DeformableContactForce(
        entity_idx=franka.idx,
        link_idx_local=franka.get_link("left_finger").idx_local,
    )
)
```

`left_finger.read()`는 모든 FEM·MPM 엔티티가 그 손가락에 주는 힘을 손가락 좌표계의 N 단위로 돌려줍니다. 손가락의 접촉
전체를 더한 값이므로 격자에 따라 달라지지 않습니다.
