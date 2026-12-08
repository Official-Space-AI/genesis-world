# 구조

이 fork는 Genesis를 다섯 곳에서 확장합니다. FEM 재료, FEM·MPM 엔티티의 getter, coupler, 센서, 레코더입니다. 나머지는
그대로이며, 추가 기능을 쓰지 않는 장면은 upstream Genesis v1.5.0과 똑같이 돌아갑니다.

## 쥐기 데이터 기록의 흐름

```text
 재료                  솔버                       coupler                      센서 / 레코더
 ----                  ----                       -------                      -------------
 FEM.Yeoh       -->  FEM 솔버 (explicit)  -->  legacy coupler  --+-->  DeformableContact  --+
 FEM.MooneyRivlin    FEM 솔버 (implicit)       SAP coupler    --+                          |
 FEM.Ogden                                                                                  +-->  GraspDataFile
 FEM.Elastic                  FEMEntity.get_cauchy_stress / get_von_mises_stress /        --+     (HDF5 + YAML)
                              get_deformation_gradient                                      |
 MPM 재료       -->  MPM 솔버  -->  MPMEntity.get_cauchy_stress / ...                     --+
                                                  카메라 (RGB, 깊이, 분할)                --+
```

1. 재료가 엔티티의 구성방정식을 정하고, 솔버가 그것으로 꼭짓점 위치를 진행시킵니다.
2. coupler가 서브스텝마다 FEM 엔티티와 강체 geom의 접촉을 풀고, 각 접촉이 꼭짓점에 준 운동량을 꼭짓점별로 기록합니다.
3. getter는 언제든 현재 위치에서 응력과 변형 기울기를 계산합니다.
4. `DeformableContact` 센서는 한 스텝의 운동량을 FEM 꼭짓점별 또는 MPM 입자별 힘, 수직력, 압력, 미끄럼 비율로
   바꾸고, `DeformableContactForce` 센서는 손가락 같은 강체 링크 하나에 걸린 힘으로 바꿉니다.
5. `GraspDataFile` 레코더는 배열 dict를 돌려주는 사용자 함수를 주기적으로 불러 HDF5에 시간축과 함께 쓰고, YAML 파일에
   그 내용을 적습니다.

## 구성 요소

### 초탄성 FEM 재료

`gs.materials.FEM.Yeoh`, `gs.materials.FEM.MooneyRivlin`, `gs.materials.FEM.Ogden`은
`genesis/engine/materials/FEM/hyperelastic.py`에 있습니다. 각자 고유 계수와 푸아송 비를 받고, 그로부터 미소 변형 전단
탄성계수 mu0, 체적 탄성계수, 영률을 계산합니다. 솔버는 `FEMModel` 열거형으로 모델을 고르며, 모델마다 응력 함수와 에너지
함수가 `genesis/engine/solvers/fem_solver.py`에 있습니다.

explicit FEM 솔버는 모든 모델을 돌립니다. implicit 솔버는 서브스텝 위치에 대해 에너지가 2차식인 `linear`와
`linear_corotated`를 돌리고, 세 초탄성 모델은 서브스텝 시작의 에너지 Hessian에서 음의 고윳값을 0으로 두어 돌립니다.
Genesis와 같이 `stable_neohookean`은 돌리지 않습니다.

### 응력과 변형 getter

`FEMEntity.get_cauchy_stress`, `get_von_mises_stress`, `get_deformation_gradient`는 어떤 솔버를 쓰든 현재 꼭짓점 위치에서
값을 계산합니다. `MPMEntity`에도 같은 세 getter가 있으며 입자의 변형 기울기로 계산합니다.
`genesis.utils.geom.von_mises_stress`는 임의의 응력 텐서에서 von Mises 응력을 계산합니다.

### coupler의 꼭짓점별 접촉 기록

FEM과 강체의 접촉을 다루는 두 coupler 모두 한 스텝 동안 각 접촉이 각 FEM 꼭짓점에 준 운동량을 기록하고
`get_fem_verts_contact`로 돌려줍니다.

| coupler | 접촉을 푸는 방식 | 기록된 힘의 쓸모 |
|---|---|---|
| legacy (기본) | 서브스텝 안에서 표면 꼭짓점을 강체 geom 표면에 멈춰 세웁니다. | 힘의 합과 마찰. 압력은 서브스텝과 메시에 따라 달라집니다. |
| SAP | 물체의 압력장으로부터 접촉을 엔티티의 탄성과 함께 풉니다. | 힘의 합, 마찰, 압력 분포. implicit FEM 솔버가 필요합니다. |

legacy coupler는 FEM 꼭짓점이 얻은 운동량의 반대를 강체 링크에 줍니다. 그래서 FEM 물체가 강체 탁자나 그리퍼에 무게를
온전히 싣습니다.

### DeformableContact 센서

`genesis/engine/sensors/deformable_contact.py`는 장면의 coupler에서 `get_fem_verts_contact`를 읽어, FEM 엔티티 하나의
꼭짓점마다 힘, 수직력, 압력, 미끄럼 비율을 돌려줍니다. 압력은 수직력을, 꼭짓점이 모두 접촉한 인접 표면 삼각형 넓이의
1/3로 나눈 값입니다.

MPM 엔티티는 legacy coupler의 `get_mpm_particles_contact`를 읽습니다. coupler는 강체 geom이 MPM 격자의 각 칸에 준
운동량을 기록하고, 그 칸에 각 입자가 보탠 질량의 비율대로 입자들에 나눕니다. 그래서 입자에 걸린 힘의 합은 칸들이 받은
운동량과 같습니다. 압력은 접촉 법선 방향의 입자 수직 응력입니다.

### DeformableContactForce 센서

같은 파일의 `DeformableContactForce` 센서는 FEM·MPM 엔티티가 강체 링크 하나에 주는 힘을 그 링크의 좌표계로
돌려줍니다. legacy coupler는 FEM 꼭짓점이나 MPM 격자 칸이 강체 링크와 접촉할 때마다 그 운동량을 링크별 정확 합산에
더합니다. 정확 합산은 스레드 순서와 상관없이 같은 결과를 냅니다. `get_links_deformable_force`는 한 스텝 동안의 합을
스텝 길이로 나눠 돌려줍니다. 그래서 링크에 걸린 힘은 `DeformableContact` 센서가 그 링크로부터 읽는 힘의 합과 정확히
반대입니다.

### GraspDataFile 레코더

`genesis/recorders/file_writers.py`의 `gs.recorders.GraspDataFile`은 레코더의 각 샘플을 HDF5 파일에 배열마다 하나의
dataset으로, `time` dataset과 함께 씁니다. 선택 의존성 `grasp`(h5py, PyYAML)가 필요합니다.

## 파일

fork가 바꾼 모든 파일은 첫 줄에 고지문을 둡니다. 목록은 릴리스 노트 `SPACEAI_RELEASE_NOTES.md`의 "Modified files" 절에
있습니다.
