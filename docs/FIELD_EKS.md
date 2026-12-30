# 기존 EKS에서 BuildSet 검증 요청

승인된 **테스트용 BuildSet**이 이미 있는 환경에서 아래 검사를 한 번 부탁드립니다. 운영 배포나 신규 자원 생성 요청은 없습니다. 대상이 없거나 버전이 다르면 실행을 중단하고 그 사실만 알려 주세요. 비용이 추가되거나 권한 변경이 필요하면 먼저 알려 주세요.

## 실행 전 확인

- 운영자가 승인한 환경에서 Git, Python 3.10 이상, AWS CLI v2, kubectl을 사용합니다. 기존 로그인과 kubeconfig를 사용합니다. 인증 정보나 고객 파일은 전달하지 마세요.
- 승인 대상은 Deployment/buildset의 workstation 컨테이너와 Service/buildset의 80번 포트입니다. 기존 단일 버전 테스트 워크로드에서 사용해 주세요. 서비스 선택자가 이 배포에만 연결되는지 확인하세요.
- 일반적인 권한은 eks:DescribeCluster, 배포·서비스 조회, Pod 조회·목록 및 pods/portforward 생성입니다. 권한 확대, 새 리소스, 재시작, 외부 공개는 하지 않습니다. 로컬 루프백에 임시 터널을 열었다 닫습니다.
- 유료 모델 호출은 없습니다. 기존 컴퓨팅 부하와 감사 로그, 데이터 전송 비용은 계약과 네트워크 구성에 따릅니다. 비용 확인이 필요하면 실행하지 마세요.

```bash
git clone --depth 1 --branch verify/e18-graphrag https://github.com/sokldjs554/BuildSet.git BuildSet-eks-e19 &&
cd BuildSet-eks-e19 &&
git rev-parse HEAD
```

BuildSet 이미지의 BUILD_SHA가 출력된 40자리 커밋과 같아야 합니다. 내부 배포 기록에서 승인한 이미지 전체 이름을 확인하세요. 가능하면 digest로 고정한 이름을 쓰세요. 자동으로 현재 값을 신뢰하지 않습니다.

아래 다섯 값을 담당자 환경에서만 입력하세요. Bash용입니다.

```bash
read -r -p 'Approved context > ' CTX
read -r -p 'Test namespace > ' NS
read -r -p 'AWS region > ' REGION
read -r -p 'EKS cluster name > ' CLUSTER
read -r -p 'Approved full image reference > ' IMAGE
python3 -m scripts.field_check eks --context "$CTX" --namespace "$NS" \
  --region "$REGION" --cluster "$CLUSTER" --image "$IMAGE"
```

## 확인 범위와 회신

현재 컨텍스트, EKS 엔드포인트, 배포 준비 상태, 이미지 문자열과 헬스 응답 SHA를 확인합니다. 2.2 V 조건에서 사건 1건·위치 4곳, 공개 제조사 질의 3건, 다른 발주 범위 거부(422), 합성 PDF 1.4~3.6 V OCR을 검사합니다. 동일한 배포 세대인지 종료 시 다시 확인합니다. 컨텍스트가 다르거나 별도 프록시·TLS 우회 설정이면 중단합니다. 각 Pod의 바이너리 증명, 부하 시험, 고객 설계 검증, DB 복구 시험은 범위 밖입니다.

**PASS와 FAIL 모두 이번 실행의 `buildset-eks-….json` 하나와 ‘기존 EKS 테스트 환경에서 직접 실행함’ 여부만 회신해 주세요.** JSON을 직접 검토하고 내부 반출 규정을 따라 주세요. 자동 전송하지 않습니다. 계정, 엔드포인트, 클러스터 이름, 네임스페이스, 이미지 주소, 고객 데이터, 로그 원문은 필요 없습니다. 파일이 없으면 실패 단계만 알려 주세요.

### 대상 버전이 없을 때

클러스터가 있어도 BuildSet이 설치돼 있다는 뜻은 아닙니다. 담당자와 배포 범위·비용을 따로 협의한 뒤 승인된 빌드 환경에서만 아래 준비 절차를 사용할 수 있습니다. 이 두 명령은 로컬 이미지와 검토용 명세를 만듭니다. 레지스트리 업로드와 클러스터 반영은 포함하지 않습니다.

```bash
SHA=$(git rev-parse HEAD)
docker build --build-arg BUILD_SHA="$SHA" -t "buildset-workstation:$SHA" .
kubectl kustomize deploy/eks > buildset-eks-review.yaml
```

기본 명세는 buildset 네임스페이스와 registry.invalid 예시 이미지를 사용합니다. 검토 후 승인된 레지스트리·네임스페이스로 바꾸고 기존 변경 관리 절차를 따르세요. 기존 배포를 임의로 교체하지 마세요.
