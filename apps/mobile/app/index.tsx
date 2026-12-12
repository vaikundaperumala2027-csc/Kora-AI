import { View, Text, StyleSheet } from 'react-native';
export default function Home() {
  return <View style={s.container}>
    <Text style={s.brand}>✦ KORA AI</Text>
    <Text style={s.title}>Think. Create. Connect.</Text>
    <Text style={s.subtitle}>Your personal AI ecosystem</Text>
    <Text style={s.note}>Mobile foundation · Backend integration pending</Text>
  </View>;
}
const s = StyleSheet.create({
  container:{flex:1,backgroundColor:'#0b1020',alignItems:'center',justifyContent:'center',padding:28},
  brand:{color:'#c4aaff',fontSize:22,fontWeight:'800',letterSpacing:4},
  title:{color:'#fff',fontSize:26,fontWeight:'700',marginTop:24,textAlign:'center'},
  subtitle:{color:'#a6aec5',fontSize:15,marginTop:10},
  note:{color:'#78839f',fontSize:12,marginTop:36,textAlign:'center'}
});
